# Hides fish greeting
function fish_greeting
end

# Colors
# Named colors come from the terminal palette, so they stay readable when
# Ghostty switches between Gruvbox Light and Dark, also over ssh and in tmux.
set -g fish_color_autosuggestion brblack
set -g fish_color_builtin brmagenta
set -g fish_color_command brblue --bold
set -g fish_color_comment brblack --italics
set -g fish_color_cwd brgreen
set -g fish_color_cwd_root brred
set -g fish_color_end bryellow
set -g fish_color_error brred --underline=curly
set -g fish_color_escape brmagenta
set -g fish_color_function brcyan --bold
set -g fish_color_history_current --bold
set -g fish_color_host brblue
set -g fish_color_keyword brred
set -g fish_color_normal normal
set -g fish_color_operator bryellow
set -g fish_color_option brcyan
set -g fish_color_param normal
set -g fish_color_quote brgreen
set -g fish_color_redirection bryellow
set -g fish_color_search_match --background=purple
set -g fish_color_status brred
set -g fish_color_user brgreen
set -g fish_color_valid_path --underline=dotted

# Git prompt status
set -g __fish_git_prompt_showdirtystate 'yes'
set -g __fish_git_prompt_showupstream auto

# Status chars
set __fish_git_prompt_char_upstream_equal ''
set __fish_git_prompt_char_upstream_ahead '↑'
set __fish_git_prompt_char_upstream_behind '↓'
set __fish_git_prompt_color_branch bryellow
set __fish_git_prompt_color_dirtystate brred
set __fish_git_prompt_color_upstream_ahead bryellow
set __fish_git_prompt_color_upstream_behind brblue

# Pager colors
set -g fish_pager_color_completion normal
set -g fish_pager_color_description brblack
set -g fish_pager_color_prefix brcyan --bold
set -g fish_pager_color_progress brcyan

# Prompt: collapse old prompts to one line. fish_prompt shows the venv itself.
set -g fish_transient_prompt 1
set -g VIRTUAL_ENV_DISABLE_PROMPT 1


fish_add_path "$HOME/.local/bin"

# ZVM
set -gx ZVM_INSTALL "$HOME/.zvm/self"

if test -d "$HOME/.zvm/bin"
    fish_add_path "$HOME/.zvm/bin"
end

if test (hostname) = "wpeb-436-19l"
    fish_add_path /usr/local/go/bin
end

if test -d "$ZVM_INSTALL"
    fish_add_path "$ZVM_INSTALL"
end


switch (uname)

    case Darwin
        # Homebrew
        if test -x /opt/homebrew/bin/brew
            eval (/opt/homebrew/bin/brew shellenv)
        end

        # Tailscale GUI app CLI
        if test -x /Applications/Tailscale.app/Contents/MacOS/Tailscale
            alias tailscale="/Applications/Tailscale.app/Contents/MacOS/Tailscale"
        end


    case Linux
        if test -d /usr/local/cuda-12.6/bin
            fish_add_path /usr/local/cuda-12.6/bin
        end
end

if test (hostname) = "ankita"
    fish_add_path --path "$HOME/.local/opt/ollama/0.40.16/bin"
    set -gx GOROOT "$HOME/.local/go"
    set -gx GOPATH "$HOME/go"

    if test -d "$GOROOT/bin"
        fish_add_path "$GOROOT/bin"
    end

    if test -d "$GOPATH/bin"
        fish_add_path "$GOPATH/bin"
    end

    # MIG
    # set -gx GPU_0_1 MIG-e1ff7c6c-30f0-5e19-a37c-6832cce8b050
    # set -gx GPU_0_2 MIG-904c8af2-f525-5638-9571-bcc6be654ee6
    # set -gx GPU_5_1 MIG-43688515-87d9-5bf1-97d7-a0c6c2471e19
    # set -gx GPU_5_2 MIG-8672e368-8ce8-5ade-8824-5c315cfb7fa7
end

# Go binaries
if command -q go
    set -l go_path (go env GOPATH 2>/dev/null)
    if test -n "$go_path"
        fish_add_path "$go_path/bin"
    end
end


# Node / fnm
if command -q fnm
    fnm env --use-on-cd --shell fish | source
end


# Move tmux socket location so that it's not dependent on /tmp
set -gx TMUX_TMPDIR "$HOME/.cache/tmux"
mkdir -p "$TMUX_TMPDIR"
chmod 700 "$TMUX_TMPDIR"

set -gx CUDA_DEVICE_ORDER PCI_BUS_ID

if status is-interactive
    # Vim
    fish_vi_key_bindings

    # Abbreviations expand as you type, so history keeps the real command
    abbr -a gs git status
    abbr -a gd git diff
    abbr -a gw --set-cursor 'git wave "%"'
    abbr -a gc --set-cursor 'git commit -m "%"'
    abbr -a lg lazygit
    abbr -a rs rsync -varzPc
    abbr -a co --command git checkout
    abbr -a pi --command uv 'pip install'
    abbr -a L --position anywhere --set-cursor '% | less'
    abbr -a dotdot --regex '^\.\.+$' --function __abbr_dots
    abbr -a !! --position anywhere --function __abbr_last_command

    # Not installed on every machine
    if command -q eza
        abbr -a ls eza
        abbr -a ll eza -la --git
        abbr -a lt eza --tree --level=2
    end
    command -q bat; and abbr -a cat bat
    command -q delta; and set -gx GIT_PAGER delta

    # Alt+A: turn a plain-English line into a command, without running it
    if command -q claude
        bind -M insert alt-a __ask_claude
        bind -M default alt-a __ask_claude
    end

    # Close brackets and quotes
    test -f $__fish_config_dir/autopair.fish; and source $__fish_config_dir/autopair.fish

    # Desktop notification when a long command ends. Ghostty hides it while the
    # pane is focused.
    set -g notify_after_ms 30000
    set -g notify_skip nvim vim vinh ssh tmux less man bat lazygit claude codex python python3 fish
    function __notify_done --on-event fish_postexec
        __notify_long_command $status $CMD_DURATION "$argv[1]"
    end

    # VS Code shell integration
    if test "$TERM_PROGRAM" = "vscode"; and command -q code
        set -l vscode_shell_integration (code --locate-shell-integration-path fish 2>/dev/null)

        if test -n "$vscode_shell_integration"; and test -f "$vscode_shell_integration"
            source "$vscode_shell_integration"
        end
    end
end
