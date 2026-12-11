#!/usr/bin/osascript -l JavaScript
// Usage: ask.js <questions.json> [repo]
// Shows each question as a macOS dialog and prints the answers as JSON.
// Question types: "single" (pick one, radio style), "multi" (pick any,
// Cmd-click), "text" (free text). single/multi get an "Other..." option
// unless "other": false. "Open tmux" on any dialog stops and prints
// {"status": "tmux", ...} with the answers given so far.
ObjC.import('Foundation')

function readJSON(path) {
  const s = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null)
  if (s.isNil()) throw new Error('cannot read ' + path)
  return JSON.parse(s.js)
}

function run(argv) {
  const spec = readJSON(argv[0])
  // Dialogs come from this process, not System Events: an AppleEvent to
  // another app times out (-1712) after about 2 minutes without an answer.
  const se = Application.currentApplication()
  se.includeStandardAdditions = true
  se.activate()

  // The repo name (argv[1]) comes first, so every dialog says where it's from.
  const repo = argv[1] || 'Claude'
  const title = spec.title ? `${repo} · ${spec.title}` : repo
  const qs = spec.questions || []
  const answers = {}
  const OTHER = 'Other...'

  // Free-text dialog; returns null when "Open tmux" is pressed.
  function askText(prompt, okName) {
    try {
      const r = se.displayDialog(prompt, {
        withTitle: title, defaultAnswer: '',
        buttons: ['Open tmux', okName], defaultButton: okName, cancelButton: 'Open tmux',
      })
      return r.textReturned
    } catch (e) {
      return null
    }
  }

  for (let i = 0; i < qs.length; i++) {
    const q = qs[i]
    const okName = i === qs.length - 1 ? 'Send' : 'Next'
    const prompt = `(${i + 1}/${qs.length}) ${q.prompt}`
    let value

    if (q.type === 'text') {
      value = askText(prompt, okName)
    } else {
      const multi = q.type === 'multi'
      const opts = (q.options || []).concat(q.other === false ? [] : [OTHER])
      const items = opts.map((o, n) => `${n + 1}. ${o}`)
      const picked = se.chooseFromList(items, {
        withTitle: title,
        withPrompt: multi ? prompt + '\n(Cmd-click to pick several)' : prompt,
        okButtonName: okName, cancelButtonName: 'Open tmux',
        multipleSelectionsAllowed: multi, emptySelectionAllowed: multi,
      })
      if (picked === false) {
        value = null
      } else {
        value = []
        for (const p of picked) {
          const o = opts[parseInt(p, 10) - 1]
          if (o !== OTHER) { value.push(o); continue }
          const t = askText(q.prompt + '\n\nOther:', okName)
          if (t === null) { value = null; break }
          value.push('Other: ' + t)
        }
      }
    }

    if (value === null) return JSON.stringify({ status: 'tmux', answers })
    answers[q.id || String(i + 1)] = value
  }
  return JSON.stringify({ status: 'answered', answers })
}
