function __abbr_dots -d "Expand ... to cd ../../, one level more per dot"
    echo cd (string repeat -n (math (string length -- $argv[1]) - 1) ../)
end
