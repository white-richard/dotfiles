function fish_prompt
    set -l last $status
    set -l arrow (test $last -eq 0; and set_color brgreen; or set_color brred)'❯'(set_color normal)' '

    if contains -- --final-rendering $argv
        echo -ns (set_color brblack) (path basename -- $PWD) ' ' $arrow
        return
    end

    # Host only when remote, so a GPU node never looks like the laptop
    set -l host
    set -q SSH_CONNECTION; and set host (set_color --bold bryellow)(prompt_hostname)(set_color normal)' '
    set -l venv
    set -q VIRTUAL_ENV; and set venv (set_color brmagenta)' '(path basename -- (path dirname -- $VIRTUAL_ENV))(set_color normal)
    set -l gpus
    set -q CUDA_VISIBLE_DEVICES; and set gpus (set_color brcyan)" gpu:$CUDA_VISIBLE_DEVICES"(set_color normal)

    echo -s $host (set_color $fish_color_cwd) (prompt_pwd) (set_color normal) (fish_git_prompt) $venv $gpus
    echo -ns $arrow
end
