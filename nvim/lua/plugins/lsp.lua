return {
  'neovim/nvim-lspconfig',
  dependencies = {
    -- Automatically install LSPs and related tools to stdpath for Neovim
    { 'mason-org/mason.nvim', config = true }, -- NOTE: Must be loaded before dependants
    -- mason-lspconfig:
    -- - Bridges the gap between LSP config names (e.g. "lua_ls") and actual Mason package names (e.g. "lua-language-server").
    -- - Used here only to allow specifying language servers by their LSP name (like "lua_ls") in `ensure_installed`.
    -- - It does not auto-configure servers — we use vim.lsp.config() + vim.lsp.enable() explicitly for full control.
    'mason-org/mason-lspconfig.nvim',
    -- mason-tool-installer:
    -- - Installs LSPs, linters, formatters, etc. by their Mason package name.
    -- - We use it to ensure all desired tools are present.
    -- - The `ensure_installed` list works with mason-lspconfig to resolve LSP names like "lua_ls".
    'WhoIsSethDaniel/mason-tool-installer.nvim',

    -- Useful status updates for LSP.
    {
      'j-hui/fidget.nvim',
      opts = {
        notification = {
          window = {
            winblend = 0, -- Background color opacity in the notification window
          },
        },
      },
    },

    -- Allows extra capabilities provided by nvim-cmp
    'hrsh7th/cmp-nvim-lsp',
  },
  config = function()
    vim.api.nvim_create_autocmd('LspAttach', {
      group = vim.api.nvim_create_augroup('kickstart-lsp-attach', { clear = true }),
      callback = function(event)
        -- Create a function that lets us more easily define mappings specific
        -- for LSP related items. It sets the mode, buffer and description for us each time.
        local map = function(keys, func, desc, mode)
          mode = mode or 'n'
          vim.keymap.set(mode, keys, func, { buffer = event.buf, desc = 'LSP: ' .. desc })
        end

        -- Jump to the definition of the word under your cursor.
        --  This is where a variable was first declared, or where a function is defined, etc.
        --  To jump back, press <C-t>.
        map('gd', require('telescope.builtin').lsp_definitions, '[G]oto [D]efinition')

        -- Find references for the word under your cursor.
        map('grr', require('telescope.builtin').lsp_references, '[G]oto [R]eferences')

        -- Jump to the implementation of the word under your cursor.
        --  Useful when your language has ways of declaring types without an actual implementation.
        map('gI', require('telescope.builtin').lsp_implementations, '[G]oto [I]mplementation')

        -- Jump to the type of the word under your cursor.
        --  Useful when you're not sure what type a variable is and you want to see
        --  the definition of its *type*, not where it was *defined*.
        map('<leader>D', require('telescope.builtin').lsp_type_definitions, 'Type [D]efinition')

        -- Fuzzy find all the symbols in your current workspace.
        --  Similar to document symbols, except searches over your entire project.
        map('<leader>ws', require('telescope.builtin').lsp_dynamic_workspace_symbols, '[W]orkspace [S]ymbols')

        -- Rename the variable under your cursor.
        --  Most Language Servers support renaming across files, etc.
        map('<leader>rn', vim.lsp.buf.rename, '[R]e[n]ame')

        -- Execute a code action, usually your cursor needs to be on top of an error
        -- or a suggestion from your LSP for this to activate.
        map('<leader>ca', vim.lsp.buf.code_action, '[C]ode [A]ction', { 'n', 'x' })

        -- WARN: This is not Goto Definition, this is Goto Declaration.
        --  For example, in C this would take you to the header.
        map('gD', vim.lsp.buf.declaration, '[G]oto [D]eclaration')

        -- Zed vim-mode equivalents
        local builtin = require 'telescope.builtin'
        map('gA', builtin.lsp_references, 'All references')
        local hover = require('core.debug_hover').hover
        map('gh', hover, 'Hover')
        map('K', hover, 'Hover')
        map('gy', builtin.lsp_type_definitions, 'Type definition')
        map('g.', vim.lsp.buf.code_action, 'Code action', { 'n', 'x' })
        map('gs', builtin.lsp_document_symbols, 'Outline')
        map('gO', builtin.lsp_document_symbols, 'Outline')
        map('gS', builtin.lsp_dynamic_workspace_symbols, 'Project symbols')
        map('cd', vim.lsp.buf.rename, 'Rename')
        map('<leader>.', vim.lsp.buf.code_action, 'Code action', { 'n', 'x' })
        map('<leader>O', builtin.lsp_document_symbols, 'Outline')
        map('<leader>gd', builtin.lsp_definitions, 'Go to definition')
        map('<leader>ga', vim.lsp.buf.code_action, 'Code action', { 'n', 'x' })
        map('<F12>', builtin.lsp_definitions, 'Go to definition')
        map('<S-F12>', builtin.lsp_implementations, 'Go to implementation')

        -- The following two autocommands are used to highlight references of the
        -- word under your cursor when your cursor rests there for a little while.
        --    See `:help CursorHold` for information about when this is executed
        -- When you move your cursor, the highlights will be cleared (the second autocommand).
        local client = vim.lsp.get_client_by_id(event.data.client_id)
        if client and client:supports_method(vim.lsp.protocol.Methods.textDocument_documentHighlight) then
          local highlight_augroup = vim.api.nvim_create_augroup('kickstart-lsp-highlight', { clear = false })
          vim.api.nvim_create_autocmd({ 'CursorHold', 'CursorHoldI' }, {
            buffer = event.buf,
            group = highlight_augroup,
            callback = vim.lsp.buf.document_highlight,
          })

          vim.api.nvim_create_autocmd({ 'CursorMoved', 'CursorMovedI' }, {
            buffer = event.buf,
            group = highlight_augroup,
            callback = vim.lsp.buf.clear_references,
          })

          vim.api.nvim_create_autocmd('LspDetach', {
            group = vim.api.nvim_create_augroup('kickstart-lsp-detach', { clear = true }),
            callback = function(event2)
              vim.lsp.buf.clear_references()
              vim.api.nvim_clear_autocmds { group = 'kickstart-lsp-highlight', buffer = event2.buf }
            end,
          })
        end

        -- The following code creates a keymap to toggle inlay hints in your
        -- code, if the language server you are using supports them
        if client and client:supports_method(vim.lsp.protocol.Methods.textDocument_inlayHint) then
          map('<leader>ih', function()
            vim.lsp.inlay_hint.enable(not vim.lsp.inlay_hint.is_enabled { bufnr = event.buf })
          end, '[T]oggle Inlay [H]ints')
        end
      end,
    })

    -- LSP servers and clients are able to communicate to each other what features they support.
    -- By default, Neovim doesn't support everything that is in the LSP specification.
    -- When you add nvim-cmp, luasnip, etc. Neovim now has *more* capabilities.
    -- So, we create new capabilities with nvim cmp, and then broadcast that to the servers.
    local capabilities = vim.lsp.protocol.make_client_capabilities()
    capabilities = vim.tbl_deep_extend('force', capabilities, require('cmp_nvim_lsp').default_capabilities())

    -- Enable the following language servers
    --
    -- Add any additional override configuration in the following tables. Available keys are:
    -- - cmd (table): Override the default command used to start the server
    -- - filetypes (table): Override the default list of associated filetypes for the server
    -- - capabilities (table): Override fields in capabilities. Can be used to disable certain LSP features.
    -- - settings (table): Override the default settings passed when initializing the server.
    local servers = {
      ts_ls = {},
      ruff = {
        init_options = {
          settings = {
            configuration = vim.fn.expand '~/.config/ruff/ruff.toml',
            -- Matches zed/settings.json. Without this ruff defaults to
            -- "editorFirst", which makes the global config above override a
            -- project's own pyproject.toml/ruff.toml -- the opposite of what
            -- Zed does, and of what none-ls's ruff CLI calls do.
            configurationPreference = 'filesystemFirst',
          },
        },
      },
      -- Python completion, auto-import, hover, rename and types. Unlike pylsp and pyright, it
      -- finds the project's .venv by itself. ruff does linting and formatting.
      ty = {
        on_init = require('core.jedi_fallback').wrap,
        settings = {
          ty = {
            configuration = {
              rules = {
                all = 'warn', -- type problems are advice, not errors
                ['unresolved-import'] = 'error',
                ['unresolved-reference'] = 'ignore', -- ruff reports undefined names
              },
            },
          },
        },
      },
      -- Only answers what ty cannot, see core/jedi_fallback.lua. Its linters are off: ruff does that.
      pylsp = {
        before_init = require('core.jedi_fallback').before_init,
        on_init = require('core.jedi_fallback').on_init,
        settings = {
          pylsp = {
            plugins = {
              pyflakes = { enabled = false },
              pycodestyle = { enabled = false },
              mccabe = { enabled = false },
              autopep8 = { enabled = false },
              yapf = { enabled = false },
            },
          },
        },
      },
      html = { filetypes = { 'html', 'twig', 'hbs' } },
      cssls = {},
      tailwindcss = {},
      -- Zed has `Dockerfile.format_on_save: "off"`; dockerls advertises
      -- formatting, so turn it off here too rather than let it format a file
      -- Zed would leave alone.
      dockerls = {
        on_attach = function(client)
          client.server_capabilities.documentFormattingProvider = false
          client.server_capabilities.documentRangeFormattingProvider = false
        end,
      },
      -- Formatting off: it would run fish_indent on every save.
      fish_lsp = {
        on_attach = function(client)
          client.server_capabilities.documentFormattingProvider = false
          client.server_capabilities.documentRangeFormattingProvider = false
        end,
      },
      sqlls = {},
      terraformls = {},
      -- Typst: Zed formats it with tinymist's built-in typstyle. null-ls has no
      -- typst source, so the BufWritePre filter in none-ls.lua falls through to
      -- this server.
      tinymist = {
        settings = {
          formatterMode = 'typstyle',
        },
      },
      jsonls = {},
      yamlls = {},
      lua_ls = {
        settings = {
          Lua = {
            completion = {
              callSnippet = 'Replace',
            },
            runtime = { version = 'LuaJIT' },
            workspace = {
              checkThirdParty = false,
              library = vim.api.nvim_get_runtime_file('', true),
            },
            diagnostics = {
              globals = { 'vim' },
              disable = { 'missing-fields' },
            },
            format = {
              enable = false,
            },
          },
        },
      },
    }

    -- Ensure the servers and tools above are installed
    local ensure_installed = vim.tbl_keys(servers or {})
    vim.list_extend(ensure_installed, {
      'stylua', -- Used to format Lua code
      'debugpy', -- Python debugger, see debug.lua
      'tree-sitter-cli', -- Builds the highlighting parsers in treesitter.lua
    })
    require('mason-tool-installer').setup { ensure_installed = ensure_installed }

    -- mason-lspconfig v2 has no `handlers` option, so register the settings
    -- above with Neovim. This must run before the setup call, which enables
    -- every server Mason has installed.
    for server_name, server in pairs(servers) do
      server.capabilities = vim.tbl_deep_extend('force', {}, capabilities, server.capabilities or {})
      vim.lsp.config(server_name, server)
    end
    -- ty replaces pyright; Mason may still have it installed, and running both doubles suggestions
    require('mason-lspconfig').setup { automatic_enable = { exclude = { 'pyright' } } }

    -- Show the message next to the line, worst problem first
    vim.diagnostic.config {
      virtual_text = { spacing = 2, prefix = '●', severity = { min = vim.diagnostic.severity.WARN } },
      severity_sort = true,
    }
  end,
}
