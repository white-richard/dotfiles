-- ty shows "Unknown" for functions behind an untyped decorator, such as most of scikit-learn.
-- jedi (inside pylsp) reads the source instead, so ask it for those. It is slower, so ty goes first.
local M = {}

-- pylsp runs only to answer these questions: hide everything else it offers from Neovim
function M.on_init(client)
  client.server_capabilities = { textDocumentSync = client.server_capabilities.textDocumentSync }
end

-- Point jedi at the project's own packages
function M.before_init(_, config)
  local root = config.root_dir and vim.fs.root(config.root_dir, '.venv')
  local env = root and root .. '/.venv' or vim.env.VIRTUAL_ENV
  config.settings.pylsp.plugins.jedi = env and { environment = env } or nil
end

local unknown = {
  ['textDocument/signatureHelp'] = function(result)
    local signature = (result.signatures or {})[1]
    return signature and signature.label:find('(...)', 1, true) == 1
  end,
  ['textDocument/hover'] = function(result)
    local text = type(result.contents) == 'table' and result.contents.value
    return text and text:find '^```python\nUnknown\n```' ~= nil
  end,
}

-- Wrap ty's requests, so hover and signature popups work as usual
function M.wrap(ty)
  local request = ty.request
  ty.request = function(self, method, params, handler, bufnr)
    local is_unknown = unknown[method]
    if not is_unknown or not handler then
      return request(self, method, params, handler, bufnr)
    end
    return request(self, method, params, function(err, result, ctx)
      local jedi = vim.lsp.get_clients({ bufnr = ctx.bufnr, name = 'pylsp' })[1]
      if err or not result or not jedi or not is_unknown(result) then
        return handler(err, result, ctx)
      end
      local sent = jedi:request(method, params, function(_, better)
        for _, signature in ipairs(better and better.signatures or {}) do
          signature.label = signature.label:gsub('^wrapper%(', '(') -- the decorator's own name
        end
        handler(nil, better or result, ctx)
      end, ctx.bufnr)
      if not sent then
        handler(nil, result, ctx)
      end
    end, bufnr)
  end
end

return M
