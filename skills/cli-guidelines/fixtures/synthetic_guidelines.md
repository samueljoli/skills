# Command Line Interface Guidelines

This small synthetic fixture is a test corpus. It is not the official upstream guide.

## Guidelines {#guidelines}

### The Basics {#the-basics}

**Return zero exit code on success, non-zero on failure.** Exit codes communicate success and failure to calling shell scripts. Distinguish error status from successful completion.

**Send output to stdout.** Place the command's primary machine readable data on standard output to support pipes.

**Send messaging to stderr.** Error messages, logs, and progress chatter belong on standard error, so stdout remains valid for downstream commands.

**Use a command-line argument parsing library where possible.** Libraries should handle arguments, flags, parsing, and error text for the user.

### Help {#help}

**Display extensive help when requested.** Both -h and --help should display useful instructions for the command and subcommands.

**Show concise help for missing required arguments.** Include usage and one example instead of printing a stack trace.

**Lead with examples.** Demonstrate the common command-line use cases before exotic options.

### Output {#output}

**Offer machine-readable formats.** Support json output for structured data consumed by scripts and web services.

**Use human-readable terminal output.** Detect whether stdout is a TTY before displaying color, a pager, or terminal-specific formatting.

**Support plain output.** Keep one record per line when a --plain flag is used for piping to grep or awk.

### Errors {#errors}

**Catch errors and rewrite them for humans.** Explain what went wrong and how to fix it, without raw internal stack traces.

**Present actionable suggestions.** Recommend corrective commands for invalid input and configuration failures.

### Arguments and flags {#arguments-and-flags}

**Prefer flags to positional arguments when clarity matters.** Use descriptive long options that are easy to read in scripts.

**Confirm before doing anything dangerous.** For destructive remote actions, require deliberate confirmation or an explicit noninteractive override. Consider dry-run.

**Never require a prompt.** Scripts need a way to provide inputs without the interactive terminal.

### Interactivity {#interactivity}

**Only prompt if stdin is an interactive terminal.** Non-TTY automation cannot respond to input prompts.

**If --no-input is passed, do not prompt.** Explain the required flags if required input is missing.

### Environment variables {#environment-variables}

**Avoid placing secrets in environment variables.** Prefer credential files, pipes, and secret-management services.

**Respect NO_COLOR and terminal settings.** Follow user and terminal preferences for colorized text.

### Signals and control characters {#signals}

**Exit quickly when Ctrl-C is pressed.** Interrupt lengthy operations and make cleanup bounded.

### Configuration {#configuration}

**Apply sensible precedence to config values.** Prefer flags, then shell environment, then project, user, and system configuration.
