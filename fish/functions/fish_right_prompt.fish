# How long the last command took, when over 2 seconds
function fish_right_prompt
    contains -- --final-rendering $argv; and return
    set -l ms $CMD_DURATION
    test -n "$ms"; and test $ms -gt 2000; or return
    set -l s (math -s0 $ms / 1000)
    set -l text {$s}s
    test $s -ge 60; and set text (math -s0 $s / 60)m(math $s % 60)s
    test $s -ge 3600; and set text (math -s0 $s / 3600)h(math -s0 "$s % 3600 / 60")m
    echo -ns (set_color brblack) $text (set_color normal)
end
