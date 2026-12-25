# oneg Studio

Send a frame-specific editing request from oneg to a chosen Pi Roam session. The plugin sends a request ID and message number. The session reads the timeline and conversation with oneg MCP, then offers edits for approval in Studio.

## Set up

Use a dedicated, trusted local Pi with Pi Roam 1.11.0 and Node 26. Build oneg first. From the repository root, choose an existing trusted media folder and a **new** Pi directory.

```sh
python3 pi_setup.py /path/to/media "$HOME/oneg-pi"
pi-roam server --dir "$HOME/oneg-pi"
```

Configure your model in Pi, start an editing session, and check that it can call `mcp__oneg__inbox`. Get that session's ID from Pi. Stop the server, then start it with the target set. In a second terminal launch Studio on the same folder.

```sh
ONEG_SESSION='your-session-id' pi-roam server --dir "$HOME/oneg-pi"
# second terminal
python3 studio.py /path/to/media
```

Choose **Send to Pi Roam** after the plugin checks in. A heartbeat indicates that the bridge is running. **Sent to Pi** means the session accepted a notification. It may still be working. If delivery fails, check the session ID and send a new note. With no heartbeat, **Send to inbox** stores the request for manual MCP pickup. Inbox notes never trigger automatic delivery. A follow-up shares the whole thread with the agent.

## Trust and operation

Use only with trusted participants and a private media directory. Every session on this Pi can access this MCP server. Anyone with write access to the SQLite database can trigger agent work. A model provider may receive project text and media through tool results and charge for runs. Keep unrelated tools disabled and confirm model permissions in Pi. Only Studio can accept a proposal through the review API. Stop the server to disable delivery. Close pending requests before switching sessions. The plugin skips queued notifications for other sessions and retries after a process crash with the same Pi request ID.

The setup copies the server plugin, pins the media path in media.ts and creates mcp.json. Keep the oneg checkout and footage at those paths. To update the plugin copy its source files again, preserving media.ts. For development install dependencies here, run `pi-roam plugin check .` and `node --import @earendil-works/pi-roam/v1/testing/register --test bridge.test.mjs`.
