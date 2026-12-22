function __ask_claude -d "Replace the typed request with a command from Claude Code"
    set -l ask (commandline | string collect)
    test -n "$ask"; or return
    set -l out (claude -p --model haiku --tools "" --strict-mcp-config --no-session-persistence \
        --system-prompt "Reply with one fish shell command for "(uname)" and nothing else. No markdown, no explanation." \
        -- "$ask" 2>/dev/null </dev/null | string match -v '```*' | string collect)
    test -n "$out"; or set out $ask
    commandline -r -- $out
    commandline -f repaint
end
