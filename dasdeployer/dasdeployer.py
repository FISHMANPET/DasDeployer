#!/usr/bin/env python3

from __future__ import annotations

import argparse
import functools
import importlib
import socket
from time import sleep, time
from typing import TYPE_CHECKING, Any, cast

from envs import ENV_ATTRS, ENVS, EnvKey
from hardware import INTERFACES, create_hardware
from pipelines import BuildState, Pipelines, QueryResult, QueryResultStatus
from rgb import Color

if TYPE_CHECKING:
    from hardware.base import DasHardware

__version__ = "0.0.0-auto.0"
__repo__ = "https://github.com/FISHMANPET/DasDeployer.git"

TITLE = ">>> Das Deployer <<<"
DEMO_MODE_NAME = "Demo Mode"

# Set up in main() from the command line arguments
hw: DasHardware
DAS_CONFIGS: list[Any] = []

key_one_time = 0.0
key_two_time = 0.0

# active_environment: EnvKey | None = None
active_environment = None
last_result = QueryResult()
keys_enabled = True
enable_main = True
select_project_index = 0
demo_mode = False
pipes: Pipelines | None = None

params: dict[str, str] = {}


def turn_one() -> None:
    print("one turned")
    global key_one_time
    key_one_time = time()
    check_keys()


def turn_two() -> None:
    print("two turned")
    global key_two_time
    key_two_time = time()
    check_keys()


def check_keys() -> None:
    global key_two_time, key_one_time
    if key_one_time and key_two_time:
        time_diff = key_one_time - key_two_time
        if time_diff >= -1 and time_diff <= 1:
            print("matched")
            key_one_time = 0.0
            key_two_time = 0.0
            deploy_question2()
        else:
            key_one_time = 0.0
            key_two_time = 0.0
            print("timer reset")


# Nifty get_ip function from Jamieson Becker https://stackoverflow.com/a/28950776
def get_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # doesn't even have to be reachable
        s.connect(('10.255.255.255', 1))
        IP = cast(str, s.getsockname()[0])
    except Exception:  # noqa: BLE001
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP


def format_lcd_message(
    *args: str
) -> str:
    final_string = ""
    for line in args:
        if len(line) > 20:
            line = line[:17] + '...'
        final_string += (line + '\n')
    return final_string


def shutdown() -> None:
    hw.lcd.message = "Switching off..."
    sleep(3)
    hw.leds.off()
    hw.system.poweroff()


def reboot() -> None:
    hw.lcd.message = "Das rebooting..."
    hw.leds.off()
    hw.system.reboot()


def reload_pipes() -> None:
    hw.lcd.message = "Reloading pipelines"
    global pipes
    pipes = DAS_CONFIGS[select_project_index].pipeline_class(DAS_CONFIGS[select_project_index])
    sleep(3)
    hw.lcd.message = format_lcd_message(
        TITLE,
        f"IP:  {get_ip()}",
        f"CPU: {round(hw.system.cpu_temperature)!s}{chr(0xDF)}",
        "Off Reset Pipes Back"
    )


# def dev_deploy() -> None:
#     deploy_question("Dev")


# def test_deploy() -> None:
#     deploy_question("Test")


# def stage_deploy() -> None:
#     deploy_question("Stage")


# def prod_deploy() -> None:
#     deploy_question("Prod")


def deploy_question(environment: EnvKey) -> None:
    print("Toggle up")
    print(environment)
    global active_environment
    active_environment = environment
    global params
    params = {}

    if pipes:
        env = pipes.config.environments[environment]
        if env:
            for prompt in env.prompted_parms:
                value = hw.keypad.prompt(prompt.allowed_chars)
                print(f"value={value} param_name={prompt.paramater_name}")
                print(f"params before={params}")
                params[prompt.paramater_name] = value
                print(f"params after={params}")
            for param in env.fixed_parms:
                params[param.name] = param.value


    if keys_enabled:
        hw.keys.one.when_pressed = turn_one
        hw.keys.two.when_pressed = turn_two
        hw.rgb.fillButton(Color.OFF)
        hw.rgb.pulseRing(Color.YELLOW)
        hw.rgb.chaseKey1(Color.YELLOW)
        hw.rgb.chaseKey2(Color.YELLOW)
        hw.lcd.message = format_lcd_message(
            TITLE,
            "Turn Keys",
            "to activate"
        )
    else:
        deploy_question2()


def deploy_question2() -> None:
    print("Toggle up2")
    if hw.keys.one.when_pressed:
        hw.keys.one.when_pressed = None
    if hw.keys.two.when_pressed:
        hw.keys.two.when_pressed = None
    if keys_enabled:
        hw.rgb.pulseKey1(Color.GREEN)
        hw.rgb.pulseKey2(Color.GREEN)
    global active_environment
    environment = active_environment
    active_environment = None

    if environment in ('Dev', 'Test', 'Stage'):
        line2 = "Deploy branch"
        env = last_result.get_env(environment)
        if env.branch:
            line3 = env.branch
        # if environment == 'Dev' and last_result.dev.branch:
        #     line3 = last_result.dev.branch
        # elif environment == 'Test' and last_result.test.branch:
        #     line3 = last_result.test.branch
        # elif environment == 'Stage' and last_result.stage.branch:
        #     line3 = last_result.stage.branch
        else:
            line3 = ""
        line4 = f"to {environment}?"
        hw.lcd.message = format_lcd_message(TITLE, line2, line3, line4)
    elif environment == 'Prod':
        line2 = "Deploy to Prod?"
        hw.lcd.message = format_lcd_message(TITLE, line2)

    hw.rgb.pulseButton(Color.RED, 1)
    hw.rgb.unicornRing(25)
    hw.big_button.when_pressed = deploy


def deploy() -> None:
    # Find what we should be deploying.
    # deploy_env = None
    for key in reversed(ENVS):
        if hw.toggles[key.lower()].value:
            deploy_env = key
            break
    else:
        return
    # if (hw.toggles.prod.value):
    #     deploy_env = "Prod"
    # elif (hw.toggles.test.value):
    #     deploy_env = "Test"
    # elif (hw.toggles.stage.value):
    #     deploy_env = "Stage"
    # elif (hw.toggles.dev.value):
    #     deploy_env = "Dev"
    # else:
    #     return

    # Approve it.

    hw.big_button.when_pressed = None
    hw.rgb.fillButton(Color.WHITE)
    hw.rgb.stopRing()
    hw.rgb.stopKey1()
    hw.rgb.stopKey2()

    hw.lcd.message = format_lcd_message(TITLE, f"Deploying to {deploy_env}")
    if pipes:
        build_result = pipes.approve(deploy_env, params)
        hw.rgb.chaseRing(Color.BLUE, 1)
        if build_result is not None:
            hw.lcd.message = format_lcd_message(
                TITLE,
                f"Build {build_result.number}",
                f"triggered to {deploy_env}"
            )


def toggle_release() -> None:
    print("Toggle down")
    global key_two_time, key_one_time
    key_one_time = 0.0
    key_two_time = 0.0
    hw.rgb.stopKey1()
    hw.rgb.stopKey2()
    if hw.keys.one.when_pressed:
        hw.keys.one.when_pressed = None
    if hw.keys.two.when_pressed:
        hw.keys.two.when_pressed = None

    if last_result is None:
        print("No last result available")
        return
    else:
        update_display(last_result)


def run_diagnostics() -> None:
    """ Diagnostic menu when Red button is held down """
    toggle_main_off()
    hw.lcd.message = format_lcd_message(
        TITLE,
        f"IP:  {get_ip()}",
        f"CPU: {round(hw.system.cpu_temperature)!s}{chr(0xDF)}",
        "Off Reset Pipes Back"
    )
    hw.switch_lights.red.on()
    hw.switch_lights.yellow.on()
    hw.switch_lights.green.on()
    hw.switch_lights.blue.on()

    hw.switches.red.wait_for_release()

    hw.switches.red.when_pressed = shutdown
    hw.switches.yellow.when_pressed = reboot
    hw.switches.green.when_pressed = reload_pipes

    hw.switches.blue.wait_for_press()

    # Blue light pressed - reset and drop out of diagnostics mode
    toggle_main_on()
    update_display(last_result)


def key_toggle() -> None:
    """ Menu for toggling key requirement when green button is held down """
    toggle_main_off()
    hw.lcd.message = format_lcd_message(
        TITLE,
        f"Keys enabled: {keys_enabled}",
        "",
        "Toggle          Back"
    )
    hw.switch_lights.red.on()
    hw.switch_lights.blue.on()

    hw.switches.green.wait_for_release()

    hw.switches.red.when_pressed = toggle_keys

    hw.switches.blue.wait_for_press()

    # Blue light pressed - reset and drop out of diagnostics mode
    toggle_main_on()
    update_display(last_result)


def toggle_keys() -> None:
    global keys_enabled
    keys_enabled = not keys_enabled
    hw.lcd.message = format_lcd_message(
        TITLE,
        f"Keys enabled: {keys_enabled}",
        "",
        "Toggle          Back"
    )


BUILD_COLORS: dict[str, tuple[int, int, int]] = {
    QueryResultStatus.SUCCEEDED: Color.GREEN,
    QueryResultStatus.FAILED: Color.RED,
    QueryResultStatus.CANCELED: Color.WHITE,
    QueryResultStatus.PARTIAL: Color.YELLOW,
    QueryResultStatus.UNKNOWN: Color.PURPLE,
}


def get_build_color(build_result: BuildState) -> tuple[int, int, int]:
    return BUILD_COLORS.get(build_result.result, Color.OFF)


def deploy_in_progress(build: BuildState, environment: str) -> None:
    print("Deploy")
    hw.rgb.fillButton(Color.WHITE)
    hw.rgb.chaseRing(Color.BLUE, 1)
    hw.lcd.message = format_lcd_message(
        TITLE,
        f"Build {build.number}",
        f"Deploying to {environment}"
    )


def deploy_finished(build: BuildState, environment: str) -> None:
    print("Finished")
    hw.rgb.fillButton(Color.WHITE)
    hw.rgb.pulseRing(get_build_color(build))
    hw.lcd.message = format_lcd_message(
        TITLE,
        f"Build {build.number}",
        f"Deployment to {environment}",
        f"Status: {build.result}"
    )


def menu_option_count() -> int:
    # Every configured project, plus Demo Mode at the end
    return len(DAS_CONFIGS) + 1


def demo_mode_selected() -> bool:
    return select_project_index == len(DAS_CONFIGS)


def menu_option_name() -> str:
    if demo_mode_selected():
        return DEMO_MODE_NAME
    return str(DAS_CONFIGS[select_project_index].name)


def select_project_previous() -> None:
    global select_project_index
    select_project_index = (select_project_index - 1) % menu_option_count()
    select_project_menu()


def select_project_next() -> None:
    global select_project_index
    select_project_index = (select_project_index + 1) % menu_option_count()
    select_project_menu()


def select_project_select() -> None:
    if demo_mode_selected():
        global demo_mode
        demo_mode = True
        return
    hw.lcd.message = format_lcd_message(
        TITLE,
        "Project Selected:",
        DAS_CONFIGS[select_project_index].name,
        "Project loading..."
    )
    global pipes
    pipes = DAS_CONFIGS[select_project_index].pipeline_class(DAS_CONFIGS[select_project_index])


def select_project_menu() -> None:
    hw.lcd.message = format_lcd_message(
        TITLE,
        "Select a project",
        menu_option_name(),
        "<-  -> Select"
    )
    hw.switch_lights.red.on()
    hw.switch_lights.yellow.on()
    hw.switch_lights.green.on()
    hw.switches.red.when_pressed = select_project_previous
    hw.switches.yellow.when_pressed = select_project_next
    hw.switches.green.when_pressed = select_project_select


def run_demo() -> None:
    """Light show only: no pipelines are loaded and only blue (held) does anything."""
    toggle_main_off()
    hw.lcd.message = format_lcd_message(TITLE, "", DEMO_MODE_NAME, "Hold blue to exit")
    hw.rgb.pulseButton(Color.BLUE, 1)
    hw.rgb.unicornRing(25)
    hw.rgb.chaseKey1(Color.YELLOW)
    hw.rgb.chaseKey2(Color.YELLOW)
    hw.leds.blink(0.5, 0.5, 0, 0, None, True)
    hw.switch_lights.blink(1, 1, 0.5, 0.5, None, True)
    hw.switches.blue.when_held = exit_demo


def exit_demo() -> None:
    """Blue held in demo mode: back to the project menu (app_main shows it)."""
    global demo_mode
    hw.switches.blue.when_held = None
    hw.rgb.stopKey1()
    hw.rgb.stopKey2()
    # Same lights as at startup, while the menu is up
    hw.rgb.pulseButton(Color.RED, 1)
    hw.rgb.unicornRing(25)
    hw.leds.off()
    hw.switch_lights.off()
    demo_mode = False


# def env_rows(result: QueryResult):



def update_display(result: QueryResult) -> None:
    if result is None:
        return

    for key in reversed(ENVS):
        if hw.toggles[key.lower()].value:
            env = result.get_env(key)
            if env.deploying and env.build:
                deploy_in_progress(env.build, key)
            elif env.build:
                deploy_finished(env.build, key)
            break


    # envs = (
    #     (hw.toggles.dev, result.dev, "Dev"),
    #     (hw.toggles.test, result.test, "Test"),
    #     (hw.toggles.stage, result.stage, "Stage"),
    #     (hw.toggles.prod, result.prod, "Prod"),
    # )

    # for toggle, env, name in envs:
    #     if toggle.value:
    #         if env.deploying and env.build:
    #             deploy_in_progress(env.build, name)
    #         elif env.build:
    #             deploy_finished(result, env.build, name)
    #         break
    else:
        # no toggle is up
        hw.rgb.fillButton(Color.GREEN)
        hw.rgb.fillRing(Color.OFF)
        hw.lcd.message = format_lcd_message(TITLE, DAS_CONFIGS[select_project_index].name)

    # elif (hw.toggles.dev.value):
    #     # Dev switch is up
    #     if (result.dev.deploying and result.dev.build):
    #         # Dev deployment in progress
    #         deploy_in_progress(result.dev.build, "Dev")
    #     elif result.dev.build:
    #         # Dev deployment is finished
    #         deploy_finished(result, result.dev.build, "Dev")
    #     else:
    #         pass

    # elif (hw.toggles.test.value):
    #     # Test switch is up
    #     if (result.test.deploying and result.test.build):
    #         # Test deployment in progress
    #         deploy_in_progress(result.test.build, "Test")
    #     elif result.test.build:
    #         deploy_finished(result, result.test.build, "Test")
    #     else:
    #         pass

    # elif (hw.toggles.stage.value):
    #     # Stage switch is up
    #     if (result.stage.deploying and result.stage.build):
    #         # Stage deployment in progress
    #         deploy_in_progress(result.stage.build, "Stage")
    #     elif result.stage.build:
    #         # Stage deployment is finished
    #         deploy_finished(result, result.stage.build, "Stage")
    #     else:
    #         pass

    # elif (hw.toggles.prod.value):
    #     # Prod switch is up
    #     if (result.prod.deploying and result.prod.build):
    #         # Prod deployment in progress
    #         deploy_in_progress(result.prod.build, "Prod")
    #     elif result.prod.build:
    #         # Prod deoployment is finished
    #         deploy_finished(result, result.prod.build, "Prod")
    #     else: pass

    # else:
    #     hw.rgb.fillButton(Color.GREEN)
    #     hw.rgb.fillRing(Color.OFF)
    #     hw.lcd.message = format_lcd_message(
    #         TITLE,
    #         DAS_CONFIGS[select_project_index].name
    #     )


def toggle_main_on() -> None:
    global enable_main
    enable_main = True
    # Attach diagnotic menu to red button when held down
    hw.switches.red.when_held = run_diagnostics
    # Attach key toggle menu to green button when held down
    hw.switches.green.when_held = key_toggle
    if hw.switches.yellow.when_held:
        hw.switches.yellow.when_held = None
    if hw.switches.blue.when_held:
        hw.switches.blue.when_held = None

    for button in hw.switches:
        if button.when_pressed:
            button.when_pressed = None
    hw.switch_lights.off()

    for key in ENVS:
        toggle = hw.toggles[key.lower()]
        toggle.when_pressed = functools.partial(deploy_question, key)
        toggle.when_released = toggle_release

    # hw.toggles.dev.when_pressed = dev_deploy
    # hw.toggles.test.when_pressed = test_deploy
    # hw.toggles.stage.when_pressed = stage_deploy
    # hw.toggles.prod.when_pressed = prod_deploy

    # hw.toggles.dev.when_released = toggle_release
    # hw.toggles.test.when_released = toggle_release
    # hw.toggles.stage.when_released = toggle_release
    # hw.toggles.prod.when_released = toggle_release


def toggle_main_off() -> None:
    global enable_main
    enable_main = False
    for button in hw.switches:
        if button.when_pressed:
            button.when_pressed = None
        if button.when_held:
            button.when_held = None
    hw.switch_lights.off()

    for tog in hw.toggles:
        if tog.when_pressed:
            tog.when_pressed = None
        if tog.when_released:
            tog.when_released = None


def app_main() -> None:

    # Quick init sequence to show all is well
    hw.lcd.message = TITLE + "\n\n\n" + get_ip()
    hw.rgb.pulseButton(Color.RED, 1)
    hw.rgb.unicornRing(25)
    hw.leds.blink(0.5, 0.5, 0, 0, 2, False)
    hw.switch_lights.blink(1, 1, 0.5, 0.5, 2, False)
    hw.lcd.message = TITLE
    # Always offer the menu, since Demo Mode is an option alongside the projects.
    # Demo mode returns here when blue is held, so loop until a project loads.
    while True:
        select_project_menu()
        while not pipes and not demo_mode:
            sleep(1)
        if not demo_mode:
            break
        run_demo()
        while demo_mode:
            sleep(1)

    assert pipes is not None
    toggle_main_on()

    # Set up build polling.
    # pipes = Pipelines()
    global last_result
    last_result = pipes.get_status()

    # Display loop
    while True:
        if enable_main:
            # result = pipes.get_status()

            # Set the state of the approval toggle LED's
            for key in ENVS:
                hw.toggle_lights[key.lower()].value = last_result.get_env(key).enabled
            # hw.toggle_lights.dev.value = last_result.dev.enabled
            # hw.toggle_lights.test.value = last_result.test.enabled
            # hw.toggle_lights.stage.value = last_result.stage.enabled
            # hw.toggle_lights.prod.value = last_result.prod.enabled

            # update_display(last_result)
            # sleep(1)

            if (last_result.changed):
                # Something has changed, update the display
                update_display(last_result)
                last_result.reset()
            else:
                # Nothing has changed - lets just wait a bit
                sleep(1)
        else:
            sleep(1)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Das Deployer")
    parser.add_argument(
        "--interface", choices=INTERFACES, default="pi",
        help="hardware to drive: 'pi' for the real panel (default), 'tk' for the desktop simulator")
    settings = parser.add_mutually_exclusive_group()
    settings.add_argument(
        "--settings", default="local_settings", metavar="MODULE",
        help="module providing DAS_CONFIGS (default: local_settings)")
    settings.add_argument(
        "--mock-pipelines", action="store_true",
        help="use the simulated CI backend (simulator.sim_settings) instead of real pipelines; "
             "works with either interface")
    parser.add_argument(
        "--keys-disabled", action="store_true",
        help="start with the key-turn step disabled")

    mock = parser.add_argument_group(
        "mock pipeline options", "starting state of the simulated CI backend (need --mock-pipelines)")
    mock.add_argument(
        "--mock-outcome", choices=("succeeded", "failed", "canceled", "partial"),
        help="result of builds when they finish (default: succeeded)")
    mock.add_argument(
        "--mock-build-seconds", type=int, metavar="SECONDS",
        help="how long builds take (default: 8)")
    mock.add_argument(
        "--mock-disable", action="append", default=[], choices=ENV_ATTRS,
        metavar="ENV", help="start with an environment unavailable (dev, test, stage or prod); repeatable")

    args = parser.parse_args(argv)
    if not args.mock_pipelines and (
            args.mock_outcome or args.mock_build_seconds is not None or args.mock_disable):
        parser.error("the --mock-* options require --mock-pipelines")
    return args


def setup_mock_pipelines(args: argparse.Namespace) -> None:
    """Seed the simulated CI backend from the flags and, without a GUI, start the console."""
    from simulator.backend import BACKEND
    BACKEND.configure(
        outcome=args.mock_outcome,
        build_seconds=args.mock_build_seconds,
        disabled=args.mock_disable,
    )
    if args.interface != "tk":
        # The tk window has its own controls; elsewhere use the terminal
        from simulator.console import start_console
        if not start_console():
            print(f"[mock] stdin is not a terminal; mock backend fixed at: {BACKEND.describe()}")


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    global hw, DAS_CONFIGS, keys_enabled

    settings_module = "simulator.sim_settings" if args.mock_pipelines else args.settings
    DAS_CONFIGS = importlib.import_module(settings_module).DAS_CONFIGS
    if args.keys_disabled:
        keys_enabled = False

    if args.mock_pipelines:
        setup_mock_pipelines(args)

    hw = create_hardware(args.interface, mock_pipelines=args.mock_pipelines)
    hw.run(app_main)


if __name__ == '__main__':
    main()
