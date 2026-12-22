#!/usr/bin/env fish
#
# install.fish       link everything on this machine
# install.fish -s    only the shared skills
# install.fish -o    only the Obsidian sync service (macOS)
# install.fish -d    this machine, then every SSH_MACHINES host in .env
#
# Exits 1 if anything failed. The end of the output says what failed and why.

argparse d o s -- $argv
or exit 1

set DOTFILES_DIR (cd (status dirname); and pwd)
set CONFIG_DIR "$HOME/.config"
set CLAUDE_DIR "$HOME/.claude"
set APPS fish nvim tmux zed git ruff stylua ghostty Code lazygit

# Binaries Mason installs that nvim and Zed share
set MASON_BIN "$HOME/.local/share/nvim/mason/bin"
set LOCAL_BIN "$HOME/.local/bin"
set SHARED_TOOLS shfmt stylua prettier ruff

# Each step has its own exit code so a failure can be named.
# ssh commands skip the PATH setup in .bashrc, so add ~/.local/bin, where fish may live.
set REMOTE_CMD "cd ~/.dotfiles || exit 10; git pull || exit 11; git submodule update --init || exit 12; PATH=\"\$HOME/.local/bin:\$PATH\" fish install.fish"

# --- Reporting ---

set UNCHANGED 0
set CHANGED 0
set SKIPPED 0
set FAILED
set REASONS

isatty stdout; and set USE_COLOR

function paint --argument-names color text
    if set -q USE_COLOR
        echo -s (set_color $color) $text (set_color normal)
    else
        echo $text
    end
end

function heading
    echo
    paint --bold "$argv"
end

function changed
    set -g CHANGED (math $CHANGED + 1)
    echo "  "(paint green +)" $argv"
end

function skipped --argument-names what why
    set -g SKIPPED (math $SKIPPED + 1)
    echo "  "(paint yellow -)" $what: skipped, $why"
end

function failed --argument-names what why
    set -g -a FAILED "$what"
    set -g -a REASONS "$why"
    echo "  "(paint red ✗)" $what"
end

# Run a function under a heading, then say how much of it was already done
function section --argument-names title step
    set -l before $UNCHANGED
    heading "$title"
    $step
    set -l same (math $UNCHANGED - $before)
    test $same -gt 0; and echo "  "(paint green ✓)" $same already up to date"
end

function tally
    echo "$CHANGED changed, $UNCHANGED already up to date, $SKIPPED skipped, "(count $FAILED)" failed"
end

# List failures at the end, once per reason
function show_failures
    set -q FAILED[1]; or return
    heading "Failed"
    set -l shown
    for why in $REASONS
        contains -- "$why" $shown; and continue
        set -a shown "$why"
        echo "  "(paint red ✗)" $why"
        for i in (seq (count $FAILED))
            test "$REASONS[$i]" = "$why"; and echo "      $FAILED[$i]"
        end
    end
end

# The tally stays the last line: -d reads it from each machine.
function finish
    show_failures
    echo
    tally
    not set -q FAILED[1]
    exit $status
end

# --- Steps ---

# Read one quoted value from .env
function env_value --argument-names name
    test -f "$DOTFILES_DIR/.env"; or return
    string match -rg "^$name=[\"']?(.*?)[\"']?\$" <"$DOTFILES_DIR/.env"
end

# Symlink target -> source, replacing whatever is at target
function link --argument-names source target label
    if not test -e "$source"
        set -l why "source does not exist ($source)"
        if string match -q '*/repos/*' -- (readlink "$source")
            set why "submodule not downloaded, run: git -C $DOTFILES_DIR submodule update --init"
        end
        failed "$label" "$why"
        return
    end

    if test -L "$target"; and test (readlink "$target") = "$source"
        set -g UNCHANGED (math $UNCHANGED + 1)
        return
    end

    set -l note
    if test -e "$target"; and not test -L "$target"
        set note " (replaced the existing file or folder)"
    end

    set -l error (begin
        mkdir -p (dirname "$target"); and rm -rf "$target"; and ln -s "$source" "$target"
    end 2>&1)
    if test $status -eq 0
        changed "$label$note"
    else
        failed "$label" "$error[-1]"
    end
end

# Symlink each item of a dotfiles dir into a target dir
# Extra args are item names to skip
function link_items --argument-names source_path target_path label
    for source in $source_path/*
        set -l name (basename "$source")
        contains -- $name $argv[4..]; and continue
        link "$source" "$target_path/$name" "$label/$name"
    end
end

# Run a command that prints only when it changes something
function run_step --argument-names label
    set -l output ($argv[2..] 2>&1)
    if test $status -ne 0
        set -q output[1]; or set output "failed without a message"
        failed "$label" "$output[-1]"
    else if set -q output[1]
        changed "$label"
        printf '      %s\n' $output
    else
        set -g UNCHANGED (math $UNCHANGED + 1)
    end
end

function link_skills
    link_items "$DOTFILES_DIR/skills" "$HOME/.agents/skills" codex/skills
    link_items "$DOTFILES_DIR/skills" "$CLAUDE_DIR/skills" claude/skills
end

function link_configs
    link "$DOTFILES_DIR/.bashrc" "$HOME/.bashrc" .bashrc
    for app in $APPS
        link_items "$DOTFILES_DIR/$app" "$CONFIG_DIR/$app" $app
    end
    link_items "$DOTFILES_DIR/claude" "$CLAUDE_DIR" claude skills
    run_step "codex status line" python3 "$DOTFILES_DIR/scripts/codex_status_line.py"
end

function link_formatters
    for tool in $SHARED_TOOLS
        set -l target "$LOCAL_BIN/$tool"
        if not test -x "$MASON_BIN/$tool"
            skipped $tool "not installed by Mason"
        else if test -e "$target"; and not test -L "$target"
            # Never clobber a real binary someone put here deliberately.
            skipped $tool "$target is a real file, not a link"
        else
            link "$MASON_BIN/$tool" "$target" $tool
        end
    end
end

# Install automatic syncing with real files for iCloud.
function sync_obsidian
    run_step "obsidian sync" python3 "$DOTFILES_DIR/scripts/obsidian_sync.py" --install
end

function set_macos_defaults
    # Disable the press-and-hold popup for VS Code
    run_step "VS Code key repeat" defaults write com.microsoft.VSCode ApplePressAndHoldEnabled -bool false
end

# Install on one machine. Streams its output and sets REMOTE_RESULT to one line.
function install_remote --argument-names machine
    set -l log (mktemp)
    ssh -t -o ConnectTimeout=10 "$machine" "$REMOTE_CMD" 2>&1 | tee $log
    set -l code $pipestatus[1]

    # Last line of output, without colors or ssh's own sign-off
    set -l lines (string replace -ra '\e(\[[0-9;]*m|\(B)|\r' '' <$log \
        | string match -rv '^(Connection to .* closed\.?|Shared connection to .* closed\.?|\s*)$')
    rm $log
    set -l errors (string match -r '^(?:error|fatal|ssh):.*' -- $lines)
    set -l reason $errors[1] $lines[-1]

    switch $code
        case 0 1
            set -g REMOTE_RESULT "$lines[-1]"
        case 10
            set -g REMOTE_RESULT "no ~/.dotfiles folder"
        case 11
            set -g REMOTE_RESULT "git pull failed: $reason[1]"
        case 12
            set -g REMOTE_RESULT "submodule update failed: $reason[1]"
        case 255
            set -g REMOTE_RESULT "ssh failed: $reason[1]"
        case '*'
            set -g REMOTE_RESULT "exit code $code: $reason[1]"
    end
    return $code
end

# --- Run ---

set OBSIDIAN_VAULTS (env_value OBSIDIAN_VAULTS | string split -n ":")
set SSH_MACHINES (env_value SSH_MACHINES | string split -n " ")

if set -q _flag_d; and not set -q SSH_MACHINES[1]
    echo "No SSH_MACHINES in $DOTFILES_DIR/.env" >&2
    exit 1
end

if set -q _flag_o
    if not set -q OBSIDIAN_VAULTS[1]
        echo "No OBSIDIAN_VAULTS in $DOTFILES_DIR/.env" >&2
        exit 1
    end
    section Obsidian sync_obsidian
    finish
end

section Skills link_skills
set -q _flag_s; and finish

section Configs link_configs
section Formatters link_formatters
if test (uname) = Darwin
    section macOS set_macos_defaults
    set -q OBSIDIAN_VAULTS[1]; and section Obsidian sync_obsidian
end

set -q _flag_d; or finish

# Send to every machine, then show one line for each.
show_failures
set exit_code 0

function machine_line --argument-names code name result
    if test $code -eq 0
        echo "  "(paint green ✓)" $name: $result"
    else
        set -g exit_code 1
        echo "  "(paint red ✗)" $name: $result"
    end
end

set codes (count $FAILED)
set results (tally)
for machine in $SSH_MACHINES
    heading "==> $machine"
    install_remote $machine
    set -a codes $status
    set -a results "$REMOTE_RESULT"
end

heading "Machines"
set names "this machine" $SSH_MACHINES
for i in (seq (count $names))
    machine_line $codes[$i] $names[$i] $results[$i]
end
exit $exit_code
