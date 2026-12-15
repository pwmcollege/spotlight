# Spotlight

[Play Spotlight on pwn.college](https://pwn.college/spotlight~072ac3dc/)

Each week, Spotlight features up to ten challenges from the official curriculum
and ten from community dojos. Both modules share a history. Challenges can return
once both pools run out of new picks.

## Configuration

| Repository variable | Controls |
| --- | --- |
| `ALLOW_COURSE_DOJOS` | Include course dojos. Defaults to `false`. |
| `AUTO_PRUNE_LEGACY_AWARDS` | Prune after updates. Defaults to `false`. |
| `COMMUNITY_COUNT` | Number of community picks |
| `DOJO_ID` | Destination dojo for rotation, updates, and pruning |
| `OBFUSCATE_NAME` | Set to `true` to show `?` instead of source names. |
| `OFFICIAL_COUNT` | Number of official picks |
| `RETRY_COUNT` | Extra attempts. Defaults to `3`. Set `0` to disable retries. |

Use [blacklist.yml](./blacklist.yml) to exclude duplicate, broken, or unsolvable
content by dojo, module, or challenge. If the file is missing, Rotate or Update
creates and commits an empty list.

## Workflows

1. [Rotate Challenges](./.github/workflows/rotate.yml) selects the lineup on
   Sundays at 1:37 p.m. Pacific.
2. [Update Dojo](./.github/workflows/update.yml) publishes it to pwn.college.
3. [Prune Legacy Awards](./.github/workflows/prune.yml) marks outdated awards
   stale after a successful rotation update when automatic pruning is enabled.

Rotate and Update share the [Spotlight action](./.github/actions/spotlight/).
Update keeps the same picks when retrying network or server errors.
During rotation, it replaces missing or blocked picks and adds confirmed
import bans to `blacklist.yml`. If it cannot identify the rejected pick, it
redraws the lineup. If publishing fails, it restores the previous lineup and
history.
