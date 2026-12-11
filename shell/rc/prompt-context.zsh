# On-demand Starship context indicators.
#
# While you type a matching command, a small token shows in Starship's right
# prompt and disappears as soon as the command no longer matches:
#   kubectl / k / helm … -> ⎈ [A] <cluster>   (cyan)   current kube cluster
#   python / pip …       -> [P] <version>      (yellow) active venv or .python-version
#   aws …                -> [A] <profile>      (orange) $AWS_PROFILE
#
# The hook only exports PROMPT_CTX_KUBE / _PY / _AWS; the env_var modules in
# ~/.config/starship.toml draw them. All lookups are cheap file/env reads
# refreshed once per prompt (precmd); nothing shells out to kubectl/uv/aws.
#
# Self-contained on purpose: this file is sourced by work-init.sh before
# ~/.zshrc runs, so we autoload these here (idempotent).
autoload -Uz add-zsh-hook add-zle-hook-widget

# 1. Kube context — read ~/.kube/config directly instead of running kubectl.
function _update_kube_cache() {
  local kubeconfig="${KUBECONFIG:-$HOME/.kube/config}"
  local ctx=""
  if [[ -f "$kubeconfig" ]]; then
    # Grab the current context line instantly
    ctx=$(grep -m 1 '^current-context:' "$kubeconfig" 2>/dev/null | awk '{print $2}')
  fi

  if [[ -z "$ctx" ]]; then
    _CACHED_KUBE_CTX=""
    return
  fi

  # AWS EKS contexts are full ARNs, e.g.
  #   arn:aws-us-gov:eks:us-gov-west-1:732461764173:cluster/dev-ml
  # Show "[A] <cluster>" for those; otherwise use the raw context name.
  if [[ "$ctx" == arn:aws* ]]; then
    _CACHED_KUBE_CTX="[A] ${ctx##*cluster/}"
  else
    _CACHED_KUBE_CTX="$ctx"
  fi
}
add-zsh-hook precmd _update_kube_cache

# 1b. Same idea for Python: cheap file reads only, no subprocess.
function _update_python_cache() {
  # An active virtualenv wins — show its name.
  if [[ -n "$VIRTUAL_ENV" ]]; then
    _CACHED_PY_CTX="${VIRTUAL_ENV:t}"
    return
  fi

  # Walk up for a local .python-version, the pin file uv reads.
  local dir="$PWD"
  while true; do
    if [[ -f "$dir/.python-version" ]]; then
      _CACHED_PY_CTX=$(head -n 1 "$dir/.python-version" 2>/dev/null)
      return
    fi
    [[ "$dir" == "/" ]] && break
    dir="${dir:h}"
  done

  _CACHED_PY_CTX=""
}
add-zsh-hook precmd _update_python_cache

# 1c. AWS profile — just the env var, no subprocess.
function _update_aws_cache() {
  _CACHED_AWS_CTX="${AWS_PROFILE:-default}"
}
add-zsh-hook precmd _update_aws_cache

# Export a token for Starship, or unset it so the env_var module hides.
function _prompt_context_set() {
  if [[ -n "$2" ]]; then
    export "$1=$2"
  else
    unset "$1"
  fi
}

# 2. The typing hook — picks which tokens match the current line.
function _prompt_context_on_type() {
  local kube="" py="" aws=""
  [[ "$BUFFER" == (kubectl|k|helm)\ * ]] && kube="$_CACHED_KUBE_CTX"
  [[ "$BUFFER" == (python|python3|pip|pip3|py|uv|poetry|pytest)\ * ]] && py="$_CACHED_PY_CTX"
  [[ "$BUFFER" == aws\ * ]] && aws="$_CACHED_AWS_CTX"

  # Redraw only when a token appears or disappears: each redraw runs starship,
  # and the redraw re-enters this hook, which then returns here.
  [[ "$kube|$py|$aws" == "${PROMPT_CTX_KUBE-}|${PROMPT_CTX_PY-}|${PROMPT_CTX_AWS-}" ]] && return

  _prompt_context_set PROMPT_CTX_KUBE "$kube"
  _prompt_context_set PROMPT_CTX_PY "$py"
  _prompt_context_set PROMPT_CTX_AWS "$aws"
  zle .reset-prompt 2>/dev/null
}

# 3. Register the typing hook
zle -N _prompt_context_on_type
add-zle-hook-widget line-pre-redraw _prompt_context_on_type

# 4. Start every new prompt clean, so a token from the last command doesn't
# linger; it reappears once you type a matching command again.
function _prompt_context_reset() {
  unset PROMPT_CTX_KUBE PROMPT_CTX_PY PROMPT_CTX_AWS
}
add-zsh-hook precmd _prompt_context_reset
