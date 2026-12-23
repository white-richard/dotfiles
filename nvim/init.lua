require('core.keybinds').setup() -- Keybind reference page (:Keybinds); must run before any keymap is set
require 'core.keymaps' -- Load general keymaps

require 'core.options' -- Load general options
-- require 'core.snippets' -- Custom code snippets

-- Set up the Lazy plugin manager
local lazypath = vim.fn.stdpath 'data' .. '/lazy/lazy.nvim'
if not (vim.uv or vim.loop).fs_stat(lazypath) then
  local lazyrepo = 'https://github.com/folke/lazy.nvim.git'
  local out = vim.fn.system { 'git', 'clone', '--filter=blob:none', '--branch=stable', lazyrepo, lazypath }
  if vim.v.shell_error ~= 0 then
    error('Error cloning lazy.nvim:\n' .. out)
  end
end
vim.opt.rtp:prepend(lazypath)

-- Set up plugins
require('lazy').setup({
  require 'plugins.neotree',
  require 'plugins.colortheme',
  require 'plugins.bufferline',
  require 'plugins.lualine',
  require 'plugins.treesitter',
  require 'plugins.telescope',
  require 'plugins.lsp',
  require 'plugins.none-ls',
  require 'plugins.gitsigns',
  require 'plugins.misc',
  require 'plugins.indent-blankline',
  require 'plugins.comment',
  require 'plugins.autocompletion',
  require 'plugins.toggleterm',
  require 'plugins.interestingwords',
  require 'plugins.minimap',
  require 'plugins.image',
  require 'plugins.trouble',
  require 'plugins.grug-far',
  require 'plugins.debug',
}, {
  -- Skip pkg.json files: lazy.nvim fails to start on the one in nvim-dap-view
  pkg = { sources = { 'lazy', 'rockspec' } },
})

require 'core.zed' -- Zed-mirroring keymaps
require 'core.autosave'
require 'core.session'
require 'core.signature'
require 'core.python'

-- The line beneath this is called `modeline`. See `:help modeline`
-- vim: ts=2 sts=2 sw=2 et
