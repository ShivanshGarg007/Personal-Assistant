"""Red-green TDD tests for main.py subjective-display handlers."""
import sys
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def main_module():
    """Import main.py with zmq mocked so the publisher bind doesn't run."""
    sys.modules.pop("main", None)

    fake_socket = MagicMock(name="zmq_socket")
    fake_context = MagicMock(name="zmq_context")
    fake_context.socket.return_value = fake_socket
    fake_zmq = MagicMock()
    fake_zmq.Context.return_value = fake_context
    fake_zmq.PUB = "PUB"
    fake_zmq.SUB = "SUB"

    with patch.dict(sys.modules, {"zmq": fake_zmq}):
        import main  # noqa: E402
        main._test_socket = fake_socket
        yield main

    sys.modules.pop("main", None)


def test_send_subjective_answer_publishes_via_zmq(main_module):
    assert callable(getattr(main_module, "send_subjective_answer", None))

    main_module.send_subjective_answer("Answer text body.")
    main_module._test_socket.send_string.assert_called_with(
        "subjective_answer:Answer text body."
    )


def test_send_subjective_answer_handles_empty_string(main_module):
    main_module.send_subjective_answer("")
    main_module._test_socket.send_string.assert_called_with("subjective_answer:")


def test_on_subjective_display_exists(main_module):
    assert callable(getattr(main_module, "on_subjective_display", None))


def test_on_subjective_display_short_circuits_when_no_screenshots(main_module):
    main_module.manual_screenshots.clear()
    with patch.object(main_module, "send_status") as send_status, \
         patch.object(main_module, "restore_session_status"), \
         patch.object(main_module.vision, "solve_subjective_display") as solve:
        main_module.on_subjective_display()
    send_status.assert_any_call("No Screenshot")
    solve.assert_not_called()


def test_on_subjective_display_invokes_vision_and_publishes_result(main_module):
    main_module.manual_screenshots.clear()
    main_module.manual_screenshots.append("/tmp/a.png")

    fake_kwargs = {"backend_mode": "opencode", "model_profile": "google/gemini-2.5-flash"}
    with patch.object(main_module, "get_active_request_kwargs", return_value=fake_kwargs), \
         patch.object(main_module.vision, "solve_subjective_display", return_value="ANSWER") as solve, \
         patch.object(main_module, "send_subjective_answer") as send_answer, \
         patch.object(main_module, "clear_screenshots") as clear_ss, \
         patch.object(main_module, "send_status"), \
         patch.object(main_module, "restore_session_status"), \
         patch.object(main_module.time, "sleep"):
        main_module.on_subjective_display()

    solve.assert_called_once_with(["/tmp/a.png"], **fake_kwargs)
    send_answer.assert_called_once_with("ANSWER")
    clear_ss.assert_called_once()


def test_on_subjective_display_does_not_invoke_input_sim(main_module):
    """Subjective-display answers are shown in the overlay, never typed."""
    main_module.manual_screenshots.clear()
    main_module.manual_screenshots.append("/tmp/a.png")

    fake_kwargs = {"backend_mode": "opencode", "model_profile": "google/gemini-2.5-flash"}
    with patch.object(main_module, "get_active_request_kwargs", return_value=fake_kwargs), \
         patch.object(main_module.vision, "solve_subjective_display", return_value="ANS"), \
         patch.object(main_module, "send_subjective_answer"), \
         patch.object(main_module, "clear_screenshots"), \
         patch.object(main_module, "send_status"), \
         patch.object(main_module, "restore_session_status"), \
         patch.object(main_module.time, "sleep"), \
         patch.object(main_module.input_sim, "type_text_smart") as t_smart, \
         patch.object(main_module.input_sim, "type_text_keypress") as t_kp:
        main_module.on_subjective_display()

    t_smart.assert_not_called()
    t_kp.assert_not_called()


def test_on_subjective_display_reports_failed_to_solve_when_empty(main_module):
    main_module.manual_screenshots.clear()
    main_module.manual_screenshots.append("/tmp/a.png")
    fake_kwargs = {"backend_mode": "opencode", "model_profile": "google/gemini-2.5-flash"}

    with patch.object(main_module, "get_active_request_kwargs", return_value=fake_kwargs), \
         patch.object(main_module.vision, "solve_subjective_display", return_value=None), \
         patch.object(main_module, "send_subjective_answer") as send_answer, \
         patch.object(main_module, "send_status") as send_status, \
         patch.object(main_module, "restore_session_status"):
        main_module.on_subjective_display()

    send_status.assert_any_call("Failed to Solve")
    send_answer.assert_not_called()


def test_on_refresh_clears_subjective_answer(main_module):
    with patch.object(main_module, "send_subjective_answer") as send_subj, \
         patch.object(main_module, "send_coding_answer"), \
         patch.object(main_module, "send_mcq_answer"), \
         patch.object(main_module, "clear_screenshots"), \
         patch.object(main_module, "send_status"), \
         patch.object(main_module, "restore_session_status"), \
         patch.object(main_module.time, "sleep"), \
         patch.object(main_module, "glob") as glob_mod:
        glob_mod.glob.return_value = []
        main_module.on_refresh()

    send_subj.assert_any_call("")


def test_command_listener_routes_subjective_display_message(main_module):
    fake_sub = MagicMock()
    main_module.context.socket.return_value = fake_sub
    fake_sub.recv_string.side_effect = ["subjective_display", KeyboardInterrupt()]

    with patch.object(main_module.threading, "Thread") as Thread:
        try:
            main_module.start_command_listener()
        except KeyboardInterrupt:
            pass

    targets = [call.kwargs.get("target") for call in Thread.call_args_list]
    assert main_module.on_subjective_display in targets
