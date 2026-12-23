-- Plain `nvim` inside a git project reopens the files that were open last time.
-- `nvim some_file` neither restores nor replaces the saved project.
local dir = vim.fn.stdpath 'state' .. '/sessions/'
local group = vim.api.nvim_create_augroup('project_session', { clear = true })
local active = false
local stdin = false

vim.o.sessionoptions = 'buffers,curdir,folds,tabpages,winsize'

local function session_file()
  return dir .. vim.fn.getcwd():gsub('[/:]', '%%') .. '.vim'
end

vim.api.nvim_create_autocmd('StdinReadPre', {
  group = group,
  callback = function()
    stdin = true
  end,
})

vim.api.nvim_create_autocmd('VimEnter', {
  group = group,
  nested = true, -- so restored files get highlighting and language servers
  callback = function()
    active = vim.fn.argc() == 0 and not stdin and #vim.api.nvim_list_uis() > 0 and vim.fs.root(vim.fn.getcwd(), '.git') ~= nil
    if active and vim.uv.fs_stat(session_file()) then
      vim.cmd('silent! source ' .. vim.fn.fnameescape(session_file()))
    end
  end,
})

vim.api.nvim_create_autocmd('VimLeavePre', {
  group = group,
  callback = function()
    if not active then
      return
    end
    pcall(vim.cmd, 'Neotree close')
    for _, buf in ipairs(vim.api.nvim_list_bufs()) do
      if vim.bo[buf].buflisted and vim.bo[buf].buftype == '' and vim.api.nvim_buf_get_name(buf) ~= '' then
        vim.fn.mkdir(dir, 'p')
        vim.cmd('mksession! ' .. vim.fn.fnameescape(session_file()))
        return
      end
    end
  end,
})
