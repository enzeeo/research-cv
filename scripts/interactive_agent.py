"""Run a foreground client in its own isolated, temporary work directory."""
import argparse
from provider_namespace import Namespace

parser = argparse.ArgumentParser()
parser.add_argument('client', choices=['claude', 'codex'])
client = parser.parse_args().client
if client == 'claude':
    args = ['claude', '--restricted', '--setting-sources=', '--tools=',
            '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
            '--settings', '{"disableAllHooks":true}', '--no-chrome',
            '--permission-mode', 'dontAsk', '--model', 'sonnet', '--effort', 'high']
else:
    args = ['codex', '--model', 'gpt-6.2-sol', '--sandbox', 'read-only',
            '-c', 'web_search="disabled"', '-c', 'model_reasoning_effort="high"']
    for feature in ('shell_tool','apps','plugins','multi_agent','multi_agent_v2'):
        args.extend(['--disable',feature])

namespace = Namespace(client)
try:
    raise SystemExit(namespace.launch(args, interactive=True).wait())
finally:
    namespace.close()
