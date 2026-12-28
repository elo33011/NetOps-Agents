"""How much text does each command put into the model's context? No model is called.

  python -m extension_token_usage.sizes

Start the simulator first. Token numbers are a rough guide (about 4 characters per token).
Simulator output is tiny; a real running-config or log can be hundreds of times larger.
"""
from step2_runner import runner


def main() -> None:
    sizes = []
    for device in runner.devices():
        commands = [c for c in runner.supported_commands(device) if "{" not in c]
        for start in range(0, len(commands), runner.MAX_COMMANDS):
            response = runner.run_show_commands(device, commands[start:start + runner.MAX_COMMANDS])
            if not response["ok"]:
                raise SystemExit(f"{device}: {response['error']}")
            sizes += [(len(r["output"]), device, r["command"]) for r in response["results"]]
    print(f"{'characters':>10} {'~tokens':>8}  device        command")
    for size, device, command in sorted(sizes, reverse=True):
        print(f"{size:>10,} {size // 4:>8,}  {device:12}  {command}")
    print(f"{sum(s for s, _, _ in sizes):>10,} {sum(s for s, _, _ in sizes) // 4:>8,}  everything")


if __name__ == "__main__":
    main()
