require 'erb'

# One [[on-window-detected]] body. Pass several commands to get a run array.
def rule(app_id, *commands)
  run = if commands.size == 1
    "'#{commands.first}'"
  else
    "[\n" + commands.map { |c| "  '#{c}',\n" }.join + "]"
  end
  "if.app-id = '#{app_id}'\nrun = #{run}"
end

detected_settings = [
    rule('md.obsidian', 'move-node-to-workspace u'),
    rule('com.apple.ActivityMonitor', 'layout floating'),
    rule('org.nxnative.launcher', 'move-node-to-workspace o'),
]

if ENV.key?("WORK")
  detected_settings += [
    rule('com.apple.mail', 'close --quit-if-last-window'),
    rule('com.apple.Safari', 'close --quit-if-last-window'),
    rule('com.apple.iCal', 'close --quit-if-last-window'),
    rule('org.jkiss.dbeaver.core.product', 'move-node-to-workspace i'),
    rule('com.apple.reminders', 'close --quit-if-last-window'),
    rule('com.apple.journal', 'close --quit-if-last-window'),
    rule('com.apple.Music', 'close --quit-if-last-window'),
    rule('com.apple.systempreferences', 'layout floating'),
    rule('com.apple.calculator', 'layout floating'),
    rule('com.google.Chrome', 'move-node-to-workspace u'),
    rule('com.mosyle.macos.selfservice.business', 'move-node-to-workspace i'),
    rule('com.tinyspeck.slackmacgap', 'move-node-to-workspace u'),

    # Move Firefox to o first so the rest happens there. Flatten so it joins
    # the accordion instead of opening in its own branch, then push it to the
    # leftmost slot. 'stop' keeps it inside the workspace, so extra moves are
    # harmless.
    rule('org.mozilla.firefox', 'move-node-to-workspace o')
  ]
else
  detected_settings += [
    rule('org.mozilla.firefox', 'move-node-to-workspace u'),
    rule('com.apple.Safari', 'move-node-to-workspace u'),
  ]
end

# Resolve paths from this script's directory, so it works from ~/dotfiles or
# ~/.config and from any working directory.
dir = __dir__

template_location = File.join(dir, 'aerospace.toml.erb')
output_location = File.join(dir, 'aerospace.toml')

template = ERB.new(File.read(template_location), trim_mode: '-')
rendered_tmpl = template.result(binding)

# Check the new file with AeroSpace and put the old one back if it fails, so a
# template typo can't break the window manager.
previous = File.exist?(output_location) ? File.read(output_location) : nil
File.write(output_location, rendered_tmpl)
output = `aerospace reload-config --dry-run 2>&1`
unless $?.success?
  previous ? File.write(output_location, previous) : File.delete(output_location)
  abort "aerospace.toml failed validation, kept the previous version:\n#{output}"
end
