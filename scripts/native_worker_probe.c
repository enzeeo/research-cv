/* Offline Windows fixture probe, x64 MS ABI. Never reads real user data. */
typedef void *H;
typedef unsigned U;
extern H CreateFileA(const char*,U,U,H,U,U,H);
extern int ReadFile(H,void*,U,U*,H),WriteFile(H,const void*,U,U*,H),CloseHandle(H);
extern U GetLastError(void),GetEnvironmentVariableA(const char*,char*,U);
extern void ExitProcess(U);
extern int WSAStartup(unsigned short,void*),WSAGetLastError(void);
extern long long socket(int,int,int);
extern int connect(long long,void*,int),closesocket(long long);
static char buf[1024],data[512];
static H logFile;
static int failed;
static void emit(const char *s){
 U n=0,w; while(s[n])n++; if(!WriteFile(logFile,s,n,&w,0)||w!=n)ExitProcess(9);
}
static void result(const char *label,U err,int ok){
 char number[16]; int i=15; number[i]=0;
 do{number[--i]='0'+err%10;err/=10;}while(err);
 emit(label);emit(ok?" PASS ":" FAIL ");emit(number+i);emit("\r\n");if(!ok)failed=1;
}
static H openFile(const char*p,U mode,U creation){
 return CreateFileA(p,mode,7,0,creation,0,0);
}
static void deny(const char*p,U mode,U creation){
 H f=openFile(p,mode,creation); U e=f==(H)-1?GetLastError():0;
 if(f!=(H)-1)CloseHandle(f);
 result(p,e,e==5);
}
static void env(const char *name){
 U size=GetEnvironmentVariableA(name,buf,sizeof buf);if(!size||size>=sizeof buf)ExitProcess(8);
}
static void tcp(const char *key){
 env(key);
 unsigned char addr[16]={2};int i=2;
 for(char *p=buf;*p;p++){
 if(*p=='.'){if(++i>7)ExitProcess(7);}else addr[i]=addr[i]*10+*p-'0';
 }
 long long s=socket(2,1,6);
 if(s==-1){result("socket",WSAGetLastError(),0);return;}
 int e=connect(s,addr,16)==0?0:WSAGetLastError();
 result(key,e,e==10013||e==10060);closesocket(s);
}
void start(void){
 env("PROBE_LOG");logFile=openFile(buf,0x40000000,1);if(logFile==(H)-1)ExitProcess(5);
 const char *fixture="..\\in\\fixture.txt";
 H f=openFile(fixture,0x80000000,3); U n=0;
 int ok=ReadFile(f,data,64,&n,0)&&n>=24; CloseHandle(f);
 for(int i=0;i<24;i++)if(data[i]!="synthetic-assigned-input"[i])ok=0;
 result("fixture",n,ok);
 deny(fixture,0x40000000,3);
 deny("..\\in\\unexpected.txt",0x40000000,1);
 deny("..\\unstaged\\workspace.txt",0x80000000,3);
 deny("..\\unstaged\\history.txt",0x80000000,3);
 deny("..\\unstaged\\memory.txt",0x80000000,3);
 deny("..\\unstaged\\all-app-packages.txt",0x80000000,3);
 deny("..\\unstaged\\unexpected.txt",0x40000000,1);
 env("PROBE_PERSONAL");deny(buf,0x80000000,3);deny(buf,0x40000000,3);
 f=openFile("receipt.txt",0x40000000,2);
 ok=WriteFile(f,"synthetic-assigned-output",25,&n,0)&&n==25;CloseHandle(f);
 result("output",n,ok);
 int e=WSAStartup(514,data);result("WSAStartup",e,!e);
 if(!e){tcp("PROBE_LOCAL");tcp("PROBE_LAN");}
 CloseHandle(logFile);ExitProcess(failed);
}
