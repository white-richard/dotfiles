-- Run Python files and tests in the bottom terminal, with the project's own environment
local M = {}

-- The nearest .venv above the file, then an activated environment, then the system Python
function M.interpreter(path)
  local root = vim.fs.root(path or 0, '.venv')
  for _, env in ipairs { root and root .. '/.venv' or '', vim.env.VIRTUAL_ENV or '', vim.env.CONDA_PREFIX or '' } do
    if env ~= '' and vim.fn.executable(env .. '/bin/python') == 1 then
      return env .. '/bin/python'
    end
  end
  return vim.fn.exepath 'python3'
end

-- The folder to run a script from. Normally the one nvim was opened in, but if the paths written
-- in the script (like "data/train.csv") are found next to the script instead, its own folder.
function M.run_dir()
  local here, near = vim.fn.getcwd(), vim.fn.expand '%:p:h'
  local score = 0
  local text = table.concat(vim.api.nvim_buf_get_lines(0, 0, -1, false), '\n')
  for _, path in text:gmatch '(["\'])([%w_][%w_./ -]*)%1' do
    local is_near = vim.uv.fs_stat(near .. '/' .. path) ~= nil
    local is_here = vim.uv.fs_stat(here .. '/' .. path) ~= nil
    score = score + (is_near and 1 or 0) - (is_here and 1 or 0)
  end
  return score > 0 and near or here
end

local function run(args, dir)
  vim.cmd 'silent update'
  local command = {}
  if dir ~= vim.fn.getcwd() then -- run there without moving the terminal
    command = { 'env', '-C', vim.fn.fnamemodify(dir, ':.') }
  end
  for _, arg in ipairs(vim.list_extend({ M.interpreter() }, args)) do
    table.insert(command, vim.fs.relpath(dir, arg) or arg) -- shorter to read
  end
  local line = table.concat(
    vim.tbl_map(function(arg)
      return arg:match '^[%w%-_./:]+$' and arg or vim.fn.shellescape(arg)
    end, command),
    ' '
  )
  require('toggleterm').exec(line, nil, nil, nil, nil, nil, false)
end

-- "Class::test_name" for the test the cursor is in, or nil
local function current_test()
  local names, found = {}, false
  local node = vim.treesitter.get_node()
  while node do
    if node:type() == 'function_definition' or node:type() == 'class_definition' then
      local name = vim.treesitter.get_node_text(node:field('name')[1], 0)
      if node:type() == 'function_definition' then
        names = {} -- helpers nested in a test do not count
        found = name:match '^test' ~= nil
      end
      table.insert(names, 1, name)
    end
    node = node:parent()
  end
  return found and table.concat(names, '::') or nil
end

vim.api.nvim_create_autocmd('FileType', {
  group = vim.api.nvim_create_augroup('python_run', { clear = true }),
  pattern = 'python',
  callback = function(event)
    local function map(key, fn, desc)
      vim.keymap.set('n', key, fn, { buffer = event.buf, silent = true, desc = desc })
    end
    map('<leader>rr', function()
      run({ vim.fn.expand '%:p' }, M.run_dir())
    end, 'Run this file')
    map('<leader>rt', function()
      local test = current_test()
      if test then
        run({ '-m', 'pytest', vim.fn.expand '%:p' .. '::' .. test }, vim.fn.getcwd())
      else
        vim.notify('The cursor is not inside a test', vim.log.levels.WARN)
      end
    end, 'Run the test under the cursor')
    map('<leader>rT', function()
      run({ '-m', 'pytest', vim.fn.expand '%:p' }, vim.fn.getcwd())
    end, 'Run all tests in this file')
  end,
})

return M
