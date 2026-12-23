-- Hover that shows live values while the debugger is paused: a tensor's or array's shape, dtype
-- and device, and the value of anything else. Otherwise it is the normal hover.
local M = {}

-- Sent back as hex, so quotes and line breaks in the value survive the trip
local DESCRIBE = [[(lambda v: (
  f"{type(v).__name__} {list(v.shape)}  {v.dtype}  {getattr(v, 'device', '')}".rstrip()
  if hasattr(v, 'shape') and hasattr(v, 'dtype') else repr(v)[:1500]
).encode().hex())(%s)]]

function M.hover()
  local dap = package.loaded.dap
  local session = dap and dap.session()
  local name = vim.fn.expand '<cexpr>'
  if not (session and session.stopped_thread_id and name:match '^[%a_][%w_.]*$') then
    return vim.lsp.buf.hover()
  end
  local expression = DESCRIBE:format(name):gsub('\n%s*', ' ')
  session:evaluate({ expression = expression, context = 'hover' }, function(err, response)
    local hex = response and response.result:match "^'(%x+)'$"
    if err or not hex then -- not defined yet, or not a variable
      return vim.lsp.buf.hover()
    end
    local lines = vim.split(name .. ' = ' .. vim.text.hexdecode(hex), '\n')
    vim.lsp.util.open_floating_preview(lines, 'python', { focus_id = 'debug_hover', border = 'rounded' })
  end)
end

return M
