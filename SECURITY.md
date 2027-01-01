# Security policy

## Reporting a problem

Please don't describe a security problem in a public issue.

Use **[Report a vulnerability](https://github.com/gilbertsahumada/pib/security/advisories/new)** in the Security tab: only the maintainers can read it. If that page is not available to you, open an issue that says only that you have a security report, with no details, and we will agree on a private way to send it.

Tell us how to reproduce it, what an attacker would gain, and the version or commit. Leave out real API keys and private session files.

pib is an alpha maintained in spare time, so there is no guaranteed response time. Only the latest `main` gets fixes.

## What counts

pib runs commands and edits files with your permissions, without a sandbox, because a model asks it to. That is how it works, as in pi, and not a vulnerability by itself. These would be:

- A folder you have not trusted changes pib's settings or instructions, or runs something.
- A [plugin](docs/plugins.md) runs that you did not allow, or a call runs that one of them blocked or could not judge.
- An API key ends up in a session file, a log, a message to the model, a plugin or a server it does not belong to.
- An `https` connection accepts a certificate it should not.
- Text from a model, a file or a tool takes control of the interactive screen or of another session.
- The `write` or `edit` tool changes one of the [protected configuration files](docs/usage.md#pibs-own-configuration).

That protection is only about those two tools. `bash` can write the same files, so a model that is misled by what it reads can still change them: that is the missing sandbox, not a way around it. The link above lists what else it leaves open.
