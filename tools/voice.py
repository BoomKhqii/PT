"""Voice-output tool definition and handler for Rika.

The model receives VOICE_OUTPUT_TOOL as part of its available tools.
The executor calls set_voice_output(**arguments) after selecting this tool.
Its returned command must travel through the server response to the orb,
where the playback setting is applied.
"""


# JSON-compatible function schema for Ollama's chat tools parameter.
# This describes the function to the model; registration happens in the caller.
VOICE_OUTPUT_TOOL = {
    "type": "function",
    "function": {
        "name": "set_voice_output",
        "description": (
            "Request a change to Rika's spoken replies. Use enabled=false when "
            "the user asks to disable voice or receive text-only replies, and "
            "enabled=true when the user asks to enable spoken replies. "
            "This setting controls future reply playback. Microphone capture "
            "and wake-word detection have separate controls. The orb must "
            "apply the returned command before the change takes effect."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "enabled": {
                    "type": "boolean",
                    "description": "True enables spoken replies; false disables them.",
                },
            },
            "required": ["enabled"],
            "additionalProperties": False,
        },
    },
}


def set_voice_output(enabled: bool) -> dict:
    """Build the command that the orb uses to change future voice playback."""
    # Type hints describe the input but do not enforce it at runtime.
    # Reject strings like "false" and integers like 0 instead of guessing.
    if not isinstance(enabled, bool):
        raise ValueError("enabled must be True or False")

    # Return plain data that can be serialized into the server's JSON response.
    # The orb owns the actual setting because it runs the speech worker.
    return {
        "action": "set_voice_output",
        "enabled": enabled,
    }
