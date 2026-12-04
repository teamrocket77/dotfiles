-- kitty-scrollback.nvim launches plain `nvim` (no -u), so it would otherwise load
-- this entire config — mason/LSP/treesitter/cmp and mini.starter — before it can
-- attach. That's the slow start, and mini.starter's VimEnter races the plugin's
-- own VimEnter, which is why you sometimes land on the dashboard instead of the
-- scrollback. The kitten sets KITTY_SCROLLBACK_NVIM=true; in that mode load only
-- the scrollback plugin (which registers its own launch) and skip everything else.
if vim.env.KITTY_SCROLLBACK_NVIM == "true" then
  require("plugins.kitty-scrollback")
  return
end

local home = os.getenv("HOME")
local opts = vim.o

-- GUI/launchd/Spotlight launches don't source .zshenv, so ~/.cargo/bin (where
-- rustup installs the tree-sitter CLI) is off PATH. Both checks.lua and
-- nvim-treesitter's main-branch parser builds shell out to `tree-sitter`, so put
-- it on PATH here — before any plugin loads — regardless of how nvim was started.
local cargo_bin = home .. "/.cargo/bin"
if vim.fn.isdirectory(cargo_bin) == 1 and not (":" .. vim.env.PATH .. ":"):find(":" .. cargo_bin .. ":", 1, true) then
  vim.env.PATH = cargo_bin .. ":" .. vim.env.PATH
end

vim.g.mapleader = " "

opts.autoindent = true
opts.ignorecase = false
opts.number = true
opts.relativenumber = true
opts.shiftwidth = 4
opts.smartindent = true
opts.smarttab = true
opts.softtabstop = 2
opts.tabstop = 4
opts.wildmenu = true
opts.spell = false
vim.opt.cursorline = true

-- QoL: live :s preview in a split, keep the cursor off the screen edges,
-- predictable split placement (matters for the split-scoped pickers in mini.lua),
-- and a snappier updatetime for CursorHold / git-blame.
opts.inccommand = "split"
opts.scrolloff = 8
opts.splitright = true
opts.splitbelow = true
opts.updatetime = 250
-- vim.opt.sessionoptions = "buffers,curdir,help,resize,tabpages,terminal, winsize,winpos"

vim.cmd([[ set mouse=a ]])

local ignore_list = {
  "node_modules*",
  "*__pycache__/",
  "*pyc*",
  "*venv*",
  "*old_json*",
  "*old_csv*",
}
for _, path in ipairs(ignore_list) do
  vim.opt.wildignore:append(path)
end

vim.opt.path:append("**")
vim.opt.clipboard:append({ "unnamed" })

vim.opt.hlsearch = true
vim.g.doge_enable_mappings = 0
-- Dedicated uv venv for the Python provider:
--   uv venv --python 3.12 ~/.local/share/nvim/pynvim-venv
--   uv pip install --python ~/.local/share/nvim/pynvim-venv pynvim
vim.g.python3_host_prog = home .. "/.local/share/nvim/pynvim-venv/bin/python"
-- log level setting

vim.opt.list = true
vim.opt.listchars = { tab = "→ ", trail = "·", nbsp = "␣", extends = "›", precedes = "‹" }

-- :h option-list
-- :h E355
vim.o.directory = home .. "/.config/nvim/swapfiles/"

vim.keymap.set('n', '+', '<C-a>', { desc = 'Increment number under cursor' })
vim.keymap.set('n', '-', '<C-x>', { desc = 'Decrement number under cursor' })

-- Window navigation: single-chord maps wrapping the native <C-w> motions, so you
-- can hold Ctrl and tap h/j/k/l to walk across splits (repeatable), the way
-- kitty's winmode hjkl works. Plain keymaps, no plugin.
vim.keymap.set('n', '<C-h>', '<C-w>h', { desc = 'Go to window left' })
vim.keymap.set('n', '<C-j>', '<C-w>j', { desc = 'Go to window down' })
vim.keymap.set('n', '<C-k>', '<C-w>k', { desc = 'Go to window up' })
vim.keymap.set('n', '<C-l>', '<C-w>l', { desc = 'Go to window right' })

-- Tab navigation: mirrors kitty's winmode n/p. Single-chord, so hold Ctrl and
-- tap n / p to walk through tabs (repeatable). <leader>1..9 jump straight to a
-- tab by number (like kitty's winmode 1-5); `{count}gt` also works natively.
vim.keymap.set('n', '<C-n>', 'gt', { desc = 'Next tab' })
vim.keymap.set('n', '<C-p>', 'gT', { desc = 'Previous tab' })
for i = 1, 9 do
  vim.keymap.set('n', '<leader>' .. i, i .. 'gt', { desc = 'Go to tab ' .. i })
end

vim.keymap.set('n', '<space>e', vim.diagnostic.open_float, { desc = 'Show line diagnostics' })

-- Move between diagnostic errors
vim.keymap.set('n', '[d', vim.diagnostic.goto_prev, { desc = 'Go to previous diagnostic' })
vim.keymap.set('n', ']d', vim.diagnostic.goto_next, { desc = 'Go to next diagnostic' })

-- Put all project/buffer diagnostics into a list window
vim.keymap.set('n', '<space>q', vim.diagnostic.setloclist, { desc = 'Open diagnostic list' })

-- Zoom the current window to "fullscreen" within nvim; toggle to restore splits.
vim.api.nvim_create_user_command("ToggleZoom", function()
  if (vim.g.zoom_status or 0) == 0 then
    vim.cmd("wincmd _ | wincmd |")
    vim.g.zoom_status = 1
  else
    vim.cmd("wincmd =")
    vim.g.zoom_status = 0
  end
end, {})
vim.keymap.set("n", "<leader>0", ":ToggleZoom<CR>", { desc = "Toggle window zoom/fullscreen" })

-- Save + re-source the current file, so config edits take effect without
-- hunting for the file. Works for .lua and .vim (`:source` runs Lua natively).
vim.api.nvim_create_user_command("SRC", function()
  local file = vim.api.nvim_buf_get_name(0)
  if file == "" then
    vim.notify("SRC: current buffer has no file to source", vim.log.levels.WARN)
    return
  end
  vim.cmd("update") -- write only if modified, so on-disk == what we source
  vim.cmd("source " .. vim.fn.fnameescape(file))
  vim.notify("Sourced " .. vim.fn.fnamemodify(file, ":t"))
end, { desc = "Save + source the current file" })

-- Create a named scratch buffer that cannot be written to disk. `nofile` means
-- it isn't tied to a file, keeps no swapfile, and refuses `:w` (E382); `hide`
-- keeps its contents in memory when backgrounded so switching away won't lose it.
local function named_scratch(name, filetype)
  local buf = vim.api.nvim_create_buf(true, false) -- listed, not scratch-type
  vim.api.nvim_buf_set_name(buf, name)

  vim.bo[buf].buftype = "nofile"
  vim.bo[buf].bufhidden = "hide"
  vim.bo[buf].swapfile = false
  -- Optional filetype for syntax highlighting (e.g. `:Scratch notes.md markdown`).
  if filetype and filetype ~= "" then
    vim.bo[buf].filetype = filetype
  end

  vim.api.nvim_set_current_buf(buf)
  return buf
end

vim.api.nvim_create_user_command("Scratch", function(opts)
  named_scratch(opts.fargs[1], opts.fargs[2])
end, {
  nargs = "+",
  complete = "filetype", -- completes the 2nd arg against known filetypes
  desc = "Open a named scratch buffer that can't be written to disk; optional 2nd arg sets filetype",
})

-- Refuse :w / :wq / :sav etc. to a typo filename (`:w'`, `:w [`, `:w q`): a
-- single character or no letters/digits at all. Checked as the cmdline is
-- submitted, because an error in BufWritePre doesn't stop the write. Add ! to
-- write the file anyway.
local write_cmds = { write = true, update = true, wq = true, xit = true, exit = true, saveas = true }
vim.api.nvim_create_autocmd("CmdlineLeave", {
  desc = "Block writes to typo filenames",
  callback = function()
    if vim.v.event.cmdtype ~= ":" or vim.v.char ~= "\r" then
      return
    end
    local ok, cmd = pcall(vim.api.nvim_parse_cmd, vim.fn.getcmdline(), {})
    if not ok or not write_cmds[cmd.cmd] or cmd.bang or #cmd.args == 0 then
      return
    end
    local name = vim.fs.basename(cmd.args[1])
    if #name == 1 or not name:find("%w") then
      vim.cmd("let v:event.abort = v:true") -- vim.v.event is a copy, so set it from Vimscript
      vim.notify(("Not writing %q, looks like a typo (add ! to force)"):format(name), vim.log.levels.WARN)
    end
  end,
})

vim.api.nvim_set_hl(0, "Normal", { bg = "none" })

require("plugins.default")
vim.api.nvim_set_hl(0, "NormalFloat", { bg = "None" })
vim.api.nvim_set_hl(0, "FloatBorder", { bg = "None" })
-- True when `path` lives inside a Helm chart (a Chart.yaml sits in some ancestor
-- dir). Used to gate helm filetype detection so unrelated `templates/` dirs
-- (CloudFormation, Ansible, ...) or stray `.tpl` files stay untouched.
local function in_helm_chart(path)
  return path ~= nil and vim.fs.root(path, "Chart.yaml") ~= nil
end

-- GitLab CI: treat yaml files with a `ci` path segment (e.g. `.gitlab-ci.yml`,
-- `ci/pipeline.yml`) as `yaml.gitlab` so both gitlab_ci_ls and yamlls attach.
local function yaml_ft(path, _)
  local name = vim.fs.basename(path):lower()
  if (name == "values.yaml" or name == "values.yml" or name:match("^values%-")) and in_helm_chart(path) then
    return "yaml.helm"
  end
  -- Helm chart templates (e.g. devops/**/templates/*.yaml): these embed Go
  -- template directives ({{ ... }}) and are NOT valid YAML, so hand them to
  -- helm_ls (which lints them) as pure `helm` and keep yamlls away. Gated on a
  -- Chart.yaml ancestor so only real charts are affected.
  if path:match("/templates/") and in_helm_chart(path) then
    return "helm"
  end
  path = path:lower()
  if path:match("[/._-]ci[/._-]") or path:match("gitlab%-ci") then
    return "yaml.gitlab"
  end
  return "yaml"
end

vim.filetype.add({
  filename = {
    envrc = "sh",
    Jenkinsfile = "groovy",
  },
  pattern = {
    [".*%.[jJ]enkinsfile$"] = "groovy",
  },
  extension = {
    ["*.envrc"] = "sh",
    yml = yaml_ft,
    yaml = yaml_ft,
    -- Helm helper templates (_helpers.tpl, etc.) inside a chart -> helm; other
    -- .tpl files fall through to Neovim's default detection.
    tpl = function(path, _)
      return in_helm_chart(path) and "helm" or nil
    end,
  }
})
