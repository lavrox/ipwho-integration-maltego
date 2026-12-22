# IPWho.org transforms for Maltego

Look up an IP address with the [IPWho.org](https://www.ipwho.org) API from inside [Maltego](https://www.maltego.com). These are **local transforms**: small Python programs that Maltego runs on your own computer. An IP address goes in, and location and network entities come out.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## What you get

| Transform | Input | Output |
|---|---|---|
| IPWho.org Location | IPv4 Address | A **Location** entity: city, region, country, postal code, latitude and longitude, and the accuracy radius in km |
| IPWho.org Network | IPv4 Address | An **AS** entity (AS number, with the AS name as a property), an **Organization** entity for the organisation and for the ISP, and a **Domain** entity for the network's domain |

These transforms use location and network data only. They do not read or show the API's security fields or its connection type.

An IP location is an estimate. It can point to a network or a service provider rather than to a person or device, and VPNs, mobile networks and shared hosting all affect it. `region`, `city` and `postal code` are sometimes empty, and the transforms leave out what the API does not return.

## What you need

- The Maltego desktop client (any edition that can run local transforms).
- Python 3.10 or newer on the same computer.
- An IPWho.org API key. Create one at [ipwho.org](https://www.ipwho.org); there is a free plan.

## Install

1. Download this repository and install the one dependency, with the same Python that Maltego will run:

   ```bash
   git clone https://github.com/lavrox/ipwho-integration-maltego.git
   cd ipwho-integration-maltego
   python -m pip install -r requirements.txt
   ```

   On Windows use `py` in place of `python` if `python` is not found.

2. Give the transforms your API key with the `IPWHO_API_KEY` environment variable. The maltego-trx library documents that transform settings are not passed to local transforms, so this is the only route. Set the variable for the account that starts Maltego, then **restart Maltego** so it picks the variable up:

   - Windows: `setx IPWHO_API_KEY "your-key"` in a Command Prompt, then close and reopen Maltego.
   - macOS or Linux: add `export IPWHO_API_KEY="your-key"` to your shell profile and start Maltego from a new terminal. (A Maltego started from the desktop or Dock may not see your shell profile.)

   The key is sent only in the `X-API-Key` request header. It is never put in a URL, a graph entity or a message. A key typed into a graph entity is ignored, so it cannot travel with a shared graph. Do not save your key in any file in this folder.

3. In Maltego, open **Transforms**, then **New Local Transform**, and create one transform for each row:

   | Setting | IPWho.org Location | IPWho.org Network |
   |---|---|---|
   | Display Name | `IPWho.org Location` | `IPWho.org Network` |
   | Input Entity Type | IPv4 Address | IPv4 Address |
   | Command | full path to your Python | full path to your Python |
   | Parameters | `project.py local ipwholocation` | `project.py local ipwhonetwork` |
   | Working Directory | the folder that holds `project.py` | the folder that holds `project.py` |

   The working directory is a folder, not a file. For IPv6 addresses, create each transform again with **IPv6 Address** as the input entity type and a different display name, for example `IPWho.org Location (IPv6)`.

## Use

1. Drag an **IPv4 Address** (or **IPv6 Address**) entity onto a graph and type the address.
2. Right-click it, choose **Local Transforms**, then **IPWho.org Location** or **IPWho.org Network**.
3. Read the new entities, and their properties in the Property View.

Only public addresses are looked up. Private, loopback, link-local and multicast addresses are skipped and never leave your computer.

## Check it without Maltego

You can run a transform from a terminal. It prints the XML that Maltego reads:

```bash
export IPWHO_API_KEY="your-key"
python project.py local ipwholocation 76.102.11.203
python project.py local ipwhonetwork 76.102.11.203
```

Run the tests (they need no key and no network):

```bash
python -m pip install pytest
python -m pytest
```

## Troubleshooting

| Message or problem | What to check |
|---|---|
| `No IPWho.org API key set` | Set the `IPWHO_API_KEY` environment variable, then restart Maltego. |
| `characters that cannot be part of an API key` | Copy the key again. It should contain only plain letters, digits and punctuation. |
| `IPWho.org rejected the API key (HTTP 401)` | The key is wrong or has been revoked. Check it in your IPWho.org account. |
| `IPWho.org rate limit reached (HTTP 429)` | You have used your plan's request limit. Wait, or look at your plan. |
| `ModuleNotFoundError: maltego_trx` | Run `python -m pip install -r requirements.txt` with the same Python that Maltego uses. |
| The transform does not start | Use the full path to Python, and make sure the working directory holds `project.py`. |
| No Location entity | The API has no location for that address. Try the Network transform. |

## Notes

- Each run of a transform makes at most one API request, which counts against your plan. Skipped addresses and a missing key make none.
- These transforms are made by [IPWho.org](https://www.ipwho.org). They are not made or endorsed by Maltego Technologies.
- Install guide on ipwho.org: [ipwho.org/docs/api/maltego](https://www.ipwho.org/docs/api/maltego).
- API reference: [ipwho.org/docs](https://www.ipwho.org/docs).

## Licence

MIT. See [LICENSE](LICENSE).
