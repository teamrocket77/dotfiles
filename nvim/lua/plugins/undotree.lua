vim.pack.add({
	{
		src = "https://github.com/mbbill/undotree",
		version = "be23eacb2a63380bd79e207a738c728214ecc9d3"
	}
})

vim.keymap.set("n", "<leader>utog", vim.cmd.UndotreeToggle)

local undo_dir = os.getenv("HOME") .. "/.undodir"
if vim.fn.isdirectory(undo_dir) == 0 then
	vim.fn.mkdir(undo_dir, "p")
end
vim.opt.undodir = undo_dir
vim.opt.undofile = true
