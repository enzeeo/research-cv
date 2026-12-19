# Live synthetic workers

Run these commands in PowerShell 7 from Research. WSL Ubuntu runs Python, Bubblewrap and the signed-in Linux CLIs. Docker Desktop runs the offline Python workers. The launcher points to the existing Research space. Model calls consume account quota. Start fresh before sending prompts.

## Send a question

Use the manual pool ID printed at launch under Start fresh. Check the last turn in the log before sending. Five calls per role are allowed. Send only short synthetic questions, one at a time. Each question and response is visible in the local log. The prompt is also passed on the command line. Never include credentials, personal information, project material or links.

~~~powershell
Get-Content "experiments/$run/claude.log" -Tail 2
Get-Content "experiments/$run/codex.log" -Tail 2
wsl.exe -d Ubuntu --exec python3 -B research-cv/scripts/live_cycle.py send $run claude 'Which row is exactly 25? Return key color.'
wsl.exe -d Ubuntu --exec python3 -B research-cv/scripts/live_cycle.py send $run codex 'Which row is exactly 25? Return key color.'
~~~

The coordinator checks transport and output shape. A successful manual reply does not certify its contents. The automated cycle separately validates answers against an answer key. The current fixture has six color values. Each agent gets its own random ticket.

## Start fresh

~~~powershell
$run = 'live-' + [guid]::NewGuid().ToString('N').Substring(0,12)
./research-cv/scripts/live_herdr.ps1 -Run $run -Action boot
$run
~~~

Wait for READY in the coordinator tab and the ready file in experiments/$run. Then open both read-only log views.

~~~powershell
./research-cv/scripts/live_herdr.ps1 -Run $run -Action views
~~~

Use a new ID and replace boot with cycle for the automatic independent scoring and review. A completed automatic pair accepts ping once and stop. It does not accept new prompts. Manual pairs accept send and stop. A failed turn may require a fresh pool. Inspect logs before retrying. To intentionally end only the selected live pair, use the following command. This ends its conversations and preserves its files.

~~~powershell
wsl.exe -d Ubuntu --exec python3 -B research-cv/scripts/live_cycle.py stop $run
~~~

## Verify the providers and search

With both clients running, inspect namespace IDs, capabilities, read-only mounts, interfaces and synthetic path visibility from Ubuntu. A missing client fails the audit. To run the scout separately, pass one standalone public keyword phrase. The example consumes one provider turn and makes a public search.

~~~powershell
wsl.exe -d Ubuntu --exec python3 -B research-cv/scripts/audit_providers.py
wsl.exe -d Ubuntu --exec python3 -B research-cv/scripts/general_scout.py "Neural Radiance Fields"
~~~

The scout accepts 4 to 101 ASCII characters consisting of letters, digits, spaces and hyphens, starting with a letter or digit. Verify that queries contain only public information. A fresh Luna thread has one exact-query tool. It searches arXiv and Hugging Face Papers directly. Include a conference and year such as CVPR 2024 to restrict the search to the corresponding CVF Open Access proceedings. ICCV and WACV use the same format where their indexes are available. The scout accepts only matching paper paths and returns one title, source type and URL. Preprints and listings do not establish peer review. An empty search stays empty. There is no general web fallback. This is discovery only. The result page is not downloaded or verified. Search ranking, markup changes and rate limits may yield no suitable match. Never execute retrieved content.

## Boundaries and limitations

- The trusted host coordinator has project access. Each signed Linux client has separate Bubblewrap namespaces, a pinned binary, runtime libraries, private temporary storage, its own read-only login and no host home or workspace. Reauthenticate outside the sandbox if a login expires. The Windows CLIs are not used. Runtime upgrades require updating the approved hash. Docker workers have isolated input and output bindings and no external network.
- Claude uses a restricted streaming session with empty task tools. Codex uses an ephemeral isolated thread with no environments or inherited tools. Provider conversations persist only while running. Manual send includes bounded history from that role's coordinator log. It drops intermediate exchanges if necessary and rejects requests when the first and latest exchanges plus the question exceed 600 characters. No automatic recovery across reboots is implemented.
- Only loopback is present in each client network namespace. A trusted host relay connects only to the configured public host on port 443 for each role. Claude uses api.anthropic.com and Codex uses chatgpt.com. The separate search transport has no login and can connect to export.arxiv.org, huggingface.co and openaccess.thecvf.com only. The relay does not inspect encrypted traffic or enforce URL paths. The coordinator and relay themselves remain trusted. No resistance to kernel exploits or malicious provider infrastructure was tested.
- Run one assignment per pool. There is no autonomous research admission, cleanup, or spending authorization. Leave existing sessions open unless explicitly asked to close them.

