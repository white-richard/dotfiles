-- Python debugger. Same F-keys as Zed and VS Code, plus <leader>r versions.
local function dap(method)
  return function()
    require('dap')[method]()
  end
end

return {
  'mfussenegger/nvim-dap',
  dependencies = {
    { 'igorlfs/nvim-dap-view', opts = { auto_toggle = 'open', winbar = { default_section = 'scopes' } } }, -- variables, breakpoints and console panel
    { -- Values next to the code, cut short so a tensor does not fill the screen
      'theHamsta/nvim-dap-virtual-text',
      opts = {
        display_callback = function(variable)
          local value = variable.value:gsub('%s+', ' ')
          return ' = ' .. (#value > 60 and value:sub(1, 60) .. '…' or value)
        end,
      },
    },
  },
  keys = {
    { '<leader>rd', dap 'continue', desc = 'Debug: start or continue' },
    { '<leader>rb', dap 'toggle_breakpoint', desc = 'Debug: toggle breakpoint' },
    { '<leader>rq', dap 'terminate', desc = 'Debug: stop' },
    { '<F5>', dap 'continue', desc = 'Debug: start or continue' },
    { '<S-F5>', dap 'terminate', desc = 'Debug: stop' },
    { '<F9>', dap 'toggle_breakpoint', desc = 'Debug: toggle breakpoint' },
    { '<F10>', dap 'step_over', desc = 'Debug: step over' },
    { '<F11>', dap 'step_into', desc = 'Debug: step into' },
    { '<S-F11>', dap 'step_out', desc = 'Debug: step out' },
  },
  config = function()
    local d = require 'dap'
    d.adapters.python = {
      type = 'executable',
      command = vim.fn.stdpath 'data' .. '/mason/packages/debugpy/venv/bin/python',
      args = { '-m', 'debugpy.adapter' },
    }
    d.configurations.python = {
      {
        type = 'python',
        request = 'launch',
        name = 'This file',
        program = '${file}',
        cwd = function()
          return require('core.python').run_dir()
        end,
        console = 'integratedTerminal',
        python = function()
          return { require('core.python').interpreter() }
        end,
      },
    }
    -- Close the panel when the program ends. dap-view's own auto-close also reacts to helper
    -- processes the program starts, which hid the panel while still paused. The program's output
    -- stays open, so an error message can be read.
    for _, event in ipairs { 'event_terminated', 'disconnect' } do
      d.listeners.before[event].close_panel = function(session)
        if not session.parent then
          require('dap-view').close(false)
        end
      end
    end
    vim.fn.sign_define('DapBreakpoint', { text = '●', texthl = 'DiagnosticError' })
    vim.fn.sign_define('DapStopped', { text = '▶', texthl = 'DiagnosticWarn', linehl = 'Visual' })
  end,
}
