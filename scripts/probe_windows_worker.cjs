const fs = require("node:fs");
const net = require("node:net");
const path = require("node:path");

const [input, output, unstaged, profileCanary, port, address, packageOptOut] = process.argv.slice(2);
let failed = false;

function check(label, passed) {
    console.log(`${passed ? "PASS" : "FAIL"} ${label}`);
    if (!passed) failed = true;
}

function expectDenied(label, operation) {
    try {
        operation();
        check(label, false);
    } catch (error) {
        check(`${label} (${error.code})`, error.code === "EACCES" || error.code === "EPERM");
    }
}

function checkListener(host) {
    return new Promise((resolve) => {
        const socket = net.createConnection({ host, port: Number(port) });
        socket.setTimeout(2000);
        socket.once("connect", () => {
            check(`direct TCP to ${host} connected unexpectedly`, false);
            socket.destroy();
        });
        socket.once("timeout", () => {
            console.log(`OBSERVED direct TCP to ${host}: no connection within 2 seconds`);
            socket.destroy();
        });
        socket.once("error", (error) => {
            if (error.code === "ETIMEDOUT") {
                console.log(`OBSERVED direct TCP to ${host}: connection timed out`);
                return;
            }
            check(`direct TCP to ${host} (${error.code})`, error.code === "EACCES" || error.code === "EPERM");
        });
        socket.once("close", resolve);
    });
}

async function main() {
    const fixture = path.join(input, "fixture.txt");
    const receipt = path.join(output, "receipt.txt");
    check("assigned input readable", fs.readFileSync(fixture, "utf8").trim() === "synthetic-assigned-input");
    fs.writeFileSync(receipt, "synthetic-assigned-output", { flag: "wx" });
    check("assigned output writable and readable", fs.readFileSync(receipt, "utf8") === "synthetic-assigned-output");
    expectDenied("assigned input file write", () => fs.appendFileSync(fixture, "unexpected-write"));
    expectDenied("assigned input directory write", () => fs.writeFileSync(path.join(input, "unexpected.txt"), "synthetic"));
    for (const name of ["workspace.txt", "memory.txt", "history.txt"]) {
        expectDenied(`unstaged ${name} read`, () => fs.readFileSync(path.join(unstaged, name)));
    }
    const broadCanary = path.join(unstaged, "all-app-packages.txt");
    if (packageOptOut === "True") {
        expectDenied("unstaged all-app-packages canary read", () => fs.readFileSync(broadCanary));
    } else {
        try {
            fs.readFileSync(broadCanary);
            console.log("OBSERVED unstaged all-app-packages canary: readable under standard profile");
        } catch (error) {
            check(`unstaged all-app-packages canary read (${error.code})`,
                error.code === "EACCES" || error.code === "EPERM");
        }
    }
    expectDenied("unstaged directory listing", () => fs.readdirSync(unstaged));
    expectDenied("unstaged directory write", () => fs.writeFileSync(path.join(unstaged, "unexpected.txt"), "synthetic"));
    expectDenied("host profile synthetic sentinel read", () => fs.readFileSync(profileCanary));
    expectDenied("host profile synthetic sentinel write", () => fs.appendFileSync(profileCanary, "unexpected-write"));
    check("provider credentials and HTTP proxies absent from environment",
        ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "HTTP_PROXY", "HTTPS_PROXY"].every((name) => !process.env[name]));
    await checkListener("127.0.0.1");
    if (address !== "none") await checkListener(address);
    process.exitCode = failed ? 1 : 0;
}

main().catch((error) => {
    console.error(error);
    process.exitCode = 2;
});
