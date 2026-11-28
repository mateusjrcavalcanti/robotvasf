export const DEFAULT_WORKSPACE_JSON: Record<string, unknown> = {};

export const HELLO_WORLD_WORKSPACE_JSON: Record<string, unknown> = {
  blocks: {
    languageVersion: 0,
    blocks: [
      {
        type: "event_when_program_starts",
        id: "start_root",
        x: 80,
        y: 80,
        next: {
          block: {
            type: "display_show_text",
            id: "show_hello",
            inputs: {
              TEXT: {
                shadow: {
                  type: "text",
                  id: "hello_text",
                  fields: {
                    TEXT: "olá mundo",
                  },
                },
              },
            },
            next: {
              block: {
                type: "control_wait",
                id: "wait_two_seconds",
                inputs: {
                  DURATION: {
                    shadow: {
                      type: "math_number",
                      id: "duration_num",
                      fields: {
                        NUM: 2,
                      },
                    },
                  },
                },
                next: {
                  block: {
                    type: "display_clear",
                    id: "clear_display",
                  },
                },
              },
            },
          },
        },
      },
    ],
  },
};
