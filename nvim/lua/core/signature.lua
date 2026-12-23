-- Show a function's arguments while typing the call, like Zed's auto_signature_help
local group = vim.api.nvim_create_augroup('signature_help', { clear = true })
local popup

local function close()
  if popup and vim.api.nvim_win_is_valid(popup) then
    vim.api.nvim_win_close(popup, true)
  end
  popup = nil
end

-- True when the cursor is after an unclosed "(", here or up to 50 lines above
local function in_call()
  local row, col = unpack(vim.api.nvim_win_get_cursor(0))
  local lines = vim.api.nvim_buf_get_text(0, math.max(row - 51, 0), 0, row - 1, col, {})
  local depth = 0
  for i = #lines, 1, -1 do
    for paren in lines[i]:reverse():gmatch '[()]' do
      depth = depth + (paren == '(' and 1 or -1)
      if depth > 0 then
        return true
      end
    end
  end
  return false
end

-- While not typing, ask for it instead
vim.keymap.set('n', 'gK', function()
  vim.lsp.buf.signature_help { border = 'rounded', anchor_bias = 'above' }
end, { desc = 'Show the arguments of this call' })

vim.api.nvim_create_autocmd({ 'InsertEnter', 'TextChangedI', 'CursorMovedI' }, {
  group = group,
  callback = function(args)
    if not in_call() then
      return close()
    end
    if #vim.lsp.get_clients { bufnr = args.buf, method = 'textDocument/signatureHelp' } == 0 then
      return
    end
    vim.lsp.buf.signature_help {
      silent = true,
      focusable = false,
      border = 'rounded',
      anchor_bias = 'above',
      max_height = 8,
      close_events = { 'InsertLeave', 'BufLeave' },
    }
    vim.defer_fn(function()
      popup = vim.api.nvim_buf_is_valid(args.buf) and vim.b[args.buf].lsp_floating_preview or popup
    end, 150)
  end,
})
