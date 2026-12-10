function ,ghlink -d "Print the GitHub URL for a local file or directory: ,ghlink [PATH]"
    set -l target (path resolve -- (test -n "$argv[1]"; and echo $argv[1]; or echo .))
    if not test -e "$target"
        echo "Error: $target does not exist" >&2
        return 1
    end

    set -l dir $target
    test -d "$target"; or set dir (path dirname -- $target)

    set -l root (git -C $dir rev-parse --show-toplevel 2>/dev/null)
    or begin
        echo "Error: $target is not in a git repo" >&2
        return 1
    end

    set -l remote (git -C $dir remote get-url origin 2>/dev/null)
    or begin
        echo "Error: no 'origin' remote" >&2
        return 1
    end
    # git@github.com:o/r.git, ssh://git@github.com/o/r.git, https://github.com/o/r.git -> https://github.com/o/r
    set -l url (string replace -r '^(?:ssh://)?git@([^:/]+)[:/]' 'https://$1/' -- $remote | string replace -r '\.git$' '')

    # Branch name, or commit hash when detached
    set -l ref (git -C $dir symbolic-ref --short -q HEAD; or git -C $dir rev-parse HEAD)

    set -l rel (string replace -- (path resolve -- $root) '' $target | string trim -l -c /)
    set -l kind blob
    test -d "$target"; and set kind tree

    if test -z "$rel"
        echo "$url/tree/$ref"
    else
        echo "$url/$kind/$ref/$rel"
    end
end
