vim.pack.add({
	{ src = "https://github.com/folke/flash.nvim", version = "ec0bf2842189f65f60fd40bf3557cac1029cc932" },
	{ src = "https://github.com/folke/lazydev.nvim", version = "01bc2aacd51cf9021eb19d048e70ce3dd09f7f93" },
  { src = "https://github.com/folke/which-key.nvim", version = "fcbf4eea17cb299c02557d576f0d568878e354a4"},
  { src = "https://github.com/folke/trouble.nvim", version = "748ca2789044607f19786b1d837044544c55e80a"},
  { src = "https://github.com/folke/todo-comments.nvim.git", version = "31e3c38ce9b29781e4422fc0322eb0a21f4e8668" },
  -- LuaCATS type definitions for the wezterm API, wired into lua_ls via lazydev below
  { src = "https://github.com/gonstoll/wezterm-types", version = "bba4eacfdce545a9d5c29c69d20bbb9c90189224" },
})

vim.schedule(function()
  require("which-key").setup({})
  require("trouble").setup({})
  require("todo-comments").setup({})
  -- Feed lua_ls the wezterm API types whenever a file requires the `wezterm`
  -- module (e.g. ~/.config/wezterm/*.lua uses `require("wezterm") --[[@as Wezterm]]`).
  require("lazydev").setup({
    library = {
      { path = "wezterm-types", mods = { "wezterm" } },
    },
  })
end)

local k = vim.keymap
k.set( { "n", "x", "o" }, "s", function() require("flash").jump() end, { desc = "Flash jump" } )
k.set( { "n", "x", "o" }, "S",  function() require("flash").treesitter() end, {desc = "Flash Treesitter" })
k.set(     {"o"}, "r"               ,function() require("flash").remote() end,            {desc = "Remote Flash" })
k.set( { "o", "x" }, "R",      function() require("flash").treesitter_search() end, {desc = "Treesitter Search" })
k.set({ "n", "x" }, "<leader>ca", function()
  require("tiny-code-action").code_action()
end, { noremap = true, silent = true, desc = "Code action (tiny-code-action)" })

-- Trouble: LSP/diagnostics list. <leader>xx toggles all-project diagnostics,
-- <leader>xX just the current buffer.
k.set("n", "<leader>xx", "<cmd>Trouble diagnostics toggle<cr>", { desc = "Diagnostics (Trouble)" })
k.set("n", "<leader>xX", "<cmd>Trouble diagnostics toggle filter.buf=0<cr>", { desc = "Buffer diagnostics (Trouble)" })
k.set("n", "<leader>xt", "<cmd>Trouble todo toggle<cr>", { desc = "Todo (Trouble)" })
