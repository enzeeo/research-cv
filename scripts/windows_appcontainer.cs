using System;
using System.Collections;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;

public static class WindowsAppContainer
{
    private const int SecurityCapabilities = 0x00020009;
    private const int HandleList = 0x00020002;
    private const int AllApplicationPackagesPolicy = 0x0002000F;
    private const uint ExtendedStartupInfoPresent = 0x00080000;
    private const uint UnicodeEnvironment = 0x00000400;
    private const uint Suspended = 0x00000004;
    private const uint NoWindow = 0x08000000;

    [StructLayout(LayoutKind.Sequential)]
    private struct Capabilities
    {
        public IntPtr Sid;
        public IntPtr Groups;
        public int GroupCount;
        public int Reserved;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct InheritableHandle
    {
        public int Size;
        public IntPtr Descriptor;
        public int Inherit;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Startup
    {
        public int Size;
        public IntPtr Reserved, Desktop, Title;
        public int X, Y, XSize, YSize, XCountChars, YCountChars, FillAttribute, Flags;
        public short ShowWindow, ReservedSize;
        public IntPtr ReservedBytes, Input, Output, Error, Attributes;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct ProcessInfo
    {
        public IntPtr Process, Thread;
        public int Pid, Tid;
    }

    [DllImport("userenv.dll", CharSet = CharSet.Unicode)]
    private static extern int DeriveAppContainerSidFromAppContainerName(string name, out IntPtr sid);
    [DllImport("userenv.dll", CharSet = CharSet.Unicode)]
    private static extern int CreateAppContainerProfile(string name, string displayName, string description,
        IntPtr capabilities, int capabilityCount, out IntPtr sid);
    [DllImport("userenv.dll", CharSet = CharSet.Unicode)]
    private static extern int DeleteAppContainerProfile(string name);
    [DllImport("advapi32.dll")]
    private static extern IntPtr FreeSid(IntPtr sid);
    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);
    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool GetTokenInformation(IntPtr token, int kind, IntPtr data, int size, out int needed);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool InitializeProcThreadAttributeList(IntPtr list, int count, int flags, ref IntPtr bytes);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool UpdateProcThreadAttribute(IntPtr list, int flags, IntPtr key, IntPtr value,
        IntPtr size, IntPtr previous, IntPtr previousSize);
    [DllImport("kernel32.dll")]
    private static extern void DeleteProcThreadAttributeList(IntPtr list);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateFileW(string name, uint access, uint share, ref InheritableHandle security,
        uint creation, uint flags, IntPtr template);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateProcessW(string application, StringBuilder command, IntPtr processSecurity,
        IntPtr threadSecurity, bool inherit, uint flags, IntPtr environment, string directory,
        ref Startup startup, out ProcessInfo process);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint ResumeThread(IntPtr thread);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint WaitForSingleObject(IntPtr handle, uint timeout);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetExitCodeProcess(IntPtr process, out uint exit);
    [DllImport("kernel32.dll")]
    private static extern bool TerminateProcess(IntPtr process, uint code);
    [DllImport("kernel32.dll")]
    private static extern bool CloseHandle(IntPtr handle);

    public static string CreateProfile(string name)
    {
        IntPtr sid;
        Marshal.ThrowExceptionForHR(CreateAppContainerProfile(name, name,
            "Research offline synthetic worker check", IntPtr.Zero, 0, out sid));
        try { return new SecurityIdentifier(sid).Value; }
        finally { FreeSid(sid); }
    }

    public static void DeleteProfile(string name)
    {
        Marshal.ThrowExceptionForHR(DeleteAppContainerProfile(name));
    }

    private static IntPtr ReadToken(IntPtr token, int kind)
    {
        int size;
        GetTokenInformation(token, kind, IntPtr.Zero, 0, out size);
        if (size <= 0)
        {
            var queryError = new Win32Exception();
            throw new InvalidOperationException("Token query " + kind + ": " + queryError.Message, queryError);
        }
        IntPtr buffer = Marshal.AllocHGlobal(size);
        if (GetTokenInformation(token, kind, buffer, size, out size))
            return buffer;
        var error = new Win32Exception();
        Marshal.FreeHGlobal(buffer);
        throw error;
    }

    private static void SetAttribute(IntPtr list, int key, IntPtr data, int size)
    {
        if (!UpdateProcThreadAttribute(list, 0, new IntPtr(key), data,
            new IntPtr(size), IntPtr.Zero, IntPtr.Zero))
        {
            var error = new Win32Exception();
            throw new InvalidOperationException(String.Format("Process attribute {0:X}: {1}", key, error.Message), error);
        }
    }

    private static void CheckToken(IntPtr process, string expectedSid, bool optOutPackages)
    {
        IntPtr token;
        if (!OpenProcessToken(process, 8, out token))
            throw new Win32Exception();
        IntPtr isContainer = IntPtr.Zero;
        IntPtr container = IntPtr.Zero;
        IntPtr groups = IntPtr.Zero;
        IntPtr normalGroups = IntPtr.Zero;
        IntPtr restrictingGroups = IntPtr.Zero;
        try
        {
            isContainer = ReadToken(token, 29);
            container = ReadToken(token, 31);
            groups = ReadToken(token, 30);
            normalGroups = ReadToken(token, 2);
            restrictingGroups = ReadToken(token, 11);
            IntPtr sid = Marshal.ReadIntPtr(container);
            if (Marshal.ReadInt32(isContainer) != 1 || sid == IntPtr.Zero ||
                new SecurityIdentifier(sid).Value != expectedSid || Marshal.ReadInt32(groups) != 0 ||
                (optOutPackages && (GrantsAllApplicationPackages(normalGroups) ||
                    GrantsAllApplicationPackages(restrictingGroups))))
                throw new InvalidOperationException("Child did not receive the expected AppContainer token.");
        }
        finally
        {
            Marshal.FreeHGlobal(restrictingGroups);
            Marshal.FreeHGlobal(normalGroups);
            Marshal.FreeHGlobal(groups);
            Marshal.FreeHGlobal(container);
            Marshal.FreeHGlobal(isContainer);
            CloseHandle(token);
        }
    }

    private static bool GrantsAllApplicationPackages(IntPtr groups)
    {
        int count = Marshal.ReadInt32(groups);
        for (int index = 0; index < count; index++)
        {
            int offset = IntPtr.Size + index * (IntPtr.Size * 2);
            int attributes = Marshal.ReadInt32(groups, offset + IntPtr.Size);
            if ((attributes & 0x14) == 4 &&
                new SecurityIdentifier(Marshal.ReadIntPtr(groups, offset)).Value == "S-1-15-2-1")
                return true;
        }
        return false;
    }

    private static string Quote(string argument)
    {
        if (argument.IndexOf('"') >= 0 || argument.EndsWith("\\"))
            throw new ArgumentException("Unsupported synthetic argument.");
        if (argument.Length == 0 || argument.IndexOfAny(new[] { ' ', '\t' }) >= 0)
            return "\"" + argument + "\"";
        return argument;
    }

    public static string Run(string name, string exe, string[] arguments, string directory,
        string log, IDictionary variables, uint timeout, bool optOutPackages)
    {
        IntPtr sid;
        Marshal.ThrowExceptionForHR(DeriveAppContainerSidFromAppContainerName(name, out sid));
        IntPtr list = IntPtr.Zero;
        IntPtr security = IntPtr.Zero;
        IntPtr handles = IntPtr.Zero;
        IntPtr packagesPolicy = IntPtr.Zero;
        IntPtr environment = IntPtr.Zero;
        IntPtr input = new IntPtr(-1);
        IntPtr output = new IntPtr(-1);
        var child = new ProcessInfo();
        bool listReady = false;
        bool finished = false;
        try
        {
            var environmentLines = new SortedList(StringComparer.OrdinalIgnoreCase);
            foreach (DictionaryEntry variable in variables)
                environmentLines.Add(variable.Key, variable.Value);
            var block = new StringBuilder();
            foreach (DictionaryEntry variable in environmentLines)
                block.Append(variable.Key).Append('=').Append(variable.Value).Append('\0');
            block.Append('\0');
            environment = Marshal.StringToHGlobalUni(block.ToString());

            var inheritable = new InheritableHandle { Size = Marshal.SizeOf(typeof(InheritableHandle)), Inherit = 1 };
            input = CreateFileW("NUL", 0x80000000, 3, ref inheritable, 3, 0, IntPtr.Zero);
            if (input.ToInt64() == -1)
                throw new Win32Exception();
            output = CreateFileW(log, 0x40000000, 1, ref inheritable, 1, 0, IntPtr.Zero);
            if (output.ToInt64() == -1)
                throw new Win32Exception();
            handles = Marshal.AllocHGlobal(IntPtr.Size * 2);
            Marshal.WriteIntPtr(handles, input);
            Marshal.WriteIntPtr(handles, IntPtr.Size, output);
            int capabilityBytes = Marshal.SizeOf(typeof(Capabilities));
            security = Marshal.AllocHGlobal(capabilityBytes);
            Marshal.StructureToPtr(new Capabilities { Sid = sid }, security, false);
            packagesPolicy = Marshal.AllocHGlobal(sizeof(int));
            Marshal.WriteInt32(packagesPolicy, 1); // PROCESS_CREATION_ALL_APPLICATION_PACKAGES_OPT_OUT

            IntPtr listBytes = IntPtr.Zero;
            int attributeCount = optOutPackages ? 3 : 2;
            InitializeProcThreadAttributeList(IntPtr.Zero, attributeCount, 0, ref listBytes);
            list = Marshal.AllocHGlobal(listBytes);
            listReady = InitializeProcThreadAttributeList(list, attributeCount, 0, ref listBytes);
            if (!listReady)
                throw new Win32Exception();
            SetAttribute(list, SecurityCapabilities, security, capabilityBytes);
            SetAttribute(list, HandleList, handles, IntPtr.Size * 2);
            if (optOutPackages)
                SetAttribute(list, AllApplicationPackagesPolicy, packagesPolicy, sizeof(int));

            var startup = new Startup
            {
                Size = Marshal.SizeOf(typeof(Startup)), Flags = 0x100, Input = input,
                Output = output, Error = output, Attributes = list
            };
            var command = new StringBuilder(Quote(exe));
            foreach (string argument in arguments)
                command.Append(' ').Append(Quote(argument));
            if (!CreateProcessW(exe, command, IntPtr.Zero, IntPtr.Zero, true,
                ExtendedStartupInfoPresent | UnicodeEnvironment | Suspended | NoWindow,
                environment, directory, ref startup, out child))
            {
                var error = new Win32Exception();
                throw new InvalidOperationException("CreateProcessW: " + error.Message, error);
            }
            string expected = new SecurityIdentifier(sid).Value;
            CheckToken(child.Process, expected, optOutPackages);
            if (ResumeThread(child.Thread) == uint.MaxValue)
                throw new Win32Exception();
            uint wait = WaitForSingleObject(child.Process, timeout);
            if (wait == 258)
                throw new TimeoutException(Path.GetFileName(exe) + " exceeded the synthetic startup deadline.");
            if (wait != 0)
                throw new Win32Exception();
            finished = true;
            uint exit;
            if (!GetExitCodeProcess(child.Process, out exit))
                throw new Win32Exception();
            return String.Format("{0} pid={1} appContainer=true allApplicationPackagesOptOut={2} capabilities=0 sid={3} exit={4}",
                Path.GetFileName(exe), child.Pid, optOutPackages, expected, exit);
        }
        finally
        {
            if (child.Process != IntPtr.Zero)
            {
                if (!finished)
                {
                    TerminateProcess(child.Process, 1);
                    WaitForSingleObject(child.Process, 5000);
                }
                CloseHandle(child.Process);
                CloseHandle(child.Thread);
            }
            if (input.ToInt64() != -1)
                CloseHandle(input);
            if (output.ToInt64() != -1)
                CloseHandle(output);
            if (listReady)
                DeleteProcThreadAttributeList(list);
            Marshal.FreeHGlobal(list);
            Marshal.FreeHGlobal(security);
            Marshal.FreeHGlobal(handles);
            Marshal.FreeHGlobal(packagesPolicy);
            Marshal.FreeHGlobal(environment);
            FreeSid(sid);
        }
    }
}
