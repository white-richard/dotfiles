function __notify_long_command -a code ms line -d "Send a desktop notification through the terminal, also over ssh and tmux"
    test -n "$ms"; and test $ms -ge $notify_after_ms; or return
    set -l cmd (string split -f1 ' ' -- $line)
    contains -- "$cmd" $notify_skip; and return
    set -l title (test $code -eq 0; and echo Done; or echo "Failed ($code)")" on "(prompt_hostname)
    # Strip control characters and ';' so the command cannot break the sequence
    set -l body (string replace -ra '[[:cntrl:];]' ' ' -- $line | string shorten -m 80)
    if set -q TMUX
        printf '\ePtmux;\e\e]777;notify;%s;%s\a\e\\' "$title" "$body[1]"
    else
        printf '\e]777;notify;%s;%s\a' "$title" "$body[1]"
    end
end
