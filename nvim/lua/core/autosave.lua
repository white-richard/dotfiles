-- Save half a second after a change, like Zed's autosave. Only files inside a git
-- project, and without formatting (none-ls.lua checks vim.g.autosaving).
local group = vim.api.nvim_create_augroup('autosave', { clear = true })

local timers = {}

local function mtime(buf)
  local stat = vim.uv.fs_stat(vim.api.nvim_buf_get_name(buf))
  return stat and (stat.mtime.sec .. '.' .. stat.mtime.nsec)
end

-- Remember the version on disk, so a file changed by another program is never overwritten
vim.api.nvim_create_autocmd({ 'BufReadPost', 'BufWritePost', 'FileChangedShellPost' }, {
  group = group,
  callback = function(args)
    -- Still modified means the outside version was not loaded, so the conflict stands
    if not vim.bo[args.buf].modified then
      vim.b[args.buf].disk_mtime = mtime(args.buf)
    end
  end,
})

-- Both sides changed: warn instead of nvim's prompt, which swallows whatever is being typed
vim.api.nvim_create_autocmd('FileChangedShell', {
  group = group,
  callback = function(args)
    if vim.v.fcs_reason ~= 'conflict' then
      vim.v.fcs_choice = 'ask'
      return
    end
    vim.v.fcs_choice = ''
    local name = vim.fn.fnamemodify(args.file, ':t')
    vim.schedule(function()
      vim.notify(name .. ' changed on disk, so autosave is paused. :w! keeps yours, :e! loads theirs', vim.log.levels.WARN)
    end)
  end,
})

local function save(buf)
  local bo = vim.bo[buf]
  if not bo.modified or bo.buftype ~= '' or bo.readonly or bo.filetype:find '^git' then
    return
  end
  local on_disk = mtime(buf)
  if not on_disk or on_disk ~= vim.b[buf].disk_mtime or not vim.fs.root(buf, '.git') then
    return
  end
  vim.g.autosaving = true
  vim.api.nvim_buf_call(buf, function()
    pcall(vim.cmd, 'silent! lockmarks write')
  end)
  vim.g.autosaving = false
end

vim.api.nvim_create_autocmd({ 'TextChanged', 'TextChangedI', 'TextChangedP', 'InsertLeave' }, {
  group = group,
  callback = function(args)
    local buf = args.buf
    timers[buf] = timers[buf] or assert(vim.uv.new_timer())
    timers[buf]:start(
      500,
      0,
      vim.schedule_wrap(function()
        if vim.api.nvim_buf_is_loaded(buf) then
          save(buf)
        end
      end)
    )
  end,
})

vim.api.nvim_create_autocmd('BufWipeout', {
  group = group,
  callback = function(args)
    if timers[args.buf] then
      timers[args.buf]:close()
      timers[args.buf] = nil
    end
  end,
})
