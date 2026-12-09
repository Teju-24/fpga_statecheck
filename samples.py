# samples.py
"""
Pre-built realistic Verilog FSM examples for one-click loading
inside the Streamlit UI of FPGA StateCheck.

All four designs are complete, self-contained modules that the
verilog_parser can extract into formal Automaton objects.
"""

SAMPLES = {
    # ------------------------------------------------------------------
    # 1. Classic traffic-light controller – deliberately incomplete
    #    (missing transition from YELLOW when car_present == 1)
    # ------------------------------------------------------------------
    "traffic_light_buggy.v": r'''
// traffic_light_buggy.v
// Simple 3-state traffic light with a known missing transition
module traffic_light_buggy (
    input  wire clk,
    input  wire rst,
    input  wire car_present,   // 1 = vehicle waiting on side road
    output reg  [1:0] light    // 00=RED, 01=GREEN, 10=YELLOW
);

    // State encoding
    parameter RED    = 2'b00;
    parameter GREEN  = 2'b01;
    parameter YELLOW = 2'b10;

    reg [1:0] state, next_state;

    // Sequential logic
    always @(posedge clk or posedge rst) begin
        if (rst)
            state <= RED;
        else
            state <= next_state;
    end

    // Combinational next-state logic (BUG: incomplete case)
    always @(*) begin
        next_state = state;          // default hold
        case (state)
            RED: begin
                if (car_present)
                    next_state = GREEN;
                else
                    next_state = RED;
            end
            GREEN: begin
                // after a fixed time we go to YELLOW
                next_state = YELLOW;
            end
            YELLOW: begin
                // BUG: no transition defined when car_present == 1
                // only the car_present==0 path is written
                if (!car_present)
                    next_state = RED;
            end
            default: next_state = RED;
        endcase
    end

    // Moore output
    always @(*) begin
        case (state)
            RED:    light = 2'b00;
            GREEN:  light = 2'b01;
            YELLOW: light = 2'b10;
            default: light = 2'b00;
        endcase
    end

endmodule
''',

    # ------------------------------------------------------------------
    # 2. Correct traffic-light controller (complete & deterministic)
    # ------------------------------------------------------------------
    "traffic_light_v1.v": r'''
// traffic_light_v1.v
// Complete, deterministic 3-state traffic light
module traffic_light_v1 (
    input  wire clk,
    input  wire rst,
    input  wire car_present,
    output reg  [1:0] light
);

    parameter RED    = 2'b00;
    parameter GREEN  = 2'b01;
    parameter YELLOW = 2'b10;

    reg [1:0] state, next_state;

    always @(posedge clk or posedge rst) begin
        if (rst)
            state <= RED;
        else
            state <= next_state;
    end

    always @(*) begin
        next_state = state;
        case (state)
            RED: begin
                if (car_present)
                    next_state = GREEN;
                else
                    next_state = RED;
            end
            GREEN: begin
                next_state = YELLOW;
            end
            YELLOW: begin
                // fully specified
                if (car_present)
                    next_state = GREEN;   // another car arrived
                else
                    next_state = RED;
            end
            default: next_state = RED;
        endcase
    end

    always @(*) begin
        case (state)
            RED:    light = 2'b00;
            GREEN:  light = 2'b01;
            YELLOW: light = 2'b10;
            default: light = 2'b00;
        endcase
    end

endmodule
''',

    # ------------------------------------------------------------------
    # 3. Optimised / minimised version of the same controller
    # ------------------------------------------------------------------
    "traffic_light_v2_optimized.v": r'''
// traffic_light_v2_optimized.v
// Functionally equivalent to traffic_light_v1 but written in a
// style that the minimiser can reduce to the same 3-state machine.
module traffic_light_v2_optimized (
    input  wire clk,
    input  wire rst,
    input  wire car_present,
    output reg  [1:0] light
);

    // Explicit parameters
    parameter S_RED    = 2'b00;
    parameter S_GREEN  = 2'b01;
    parameter S_YELLOW = 2'b10;

    reg [1:0] curr, next;

    always @(posedge clk or posedge rst) begin
        if (rst)
            curr <= S_RED;
        else
            curr <= next;
    end

    always @(*) begin
        next = curr;
        case (curr)
            S_RED: begin
                next = car_present ? S_GREEN : S_RED;
            end
            S_GREEN: begin
                next = S_YELLOW;
            end
            S_YELLOW: begin
                next = car_present ? S_GREEN : S_RED;
            end
            default: next = S_RED;
        endcase
    end

    // Output logic identical to v1
    always @(*) begin
        case (curr)
            S_RED:    light = 2'b00;
            S_GREEN:  light = 2'b01;
            S_YELLOW: light = 2'b10;
            default:  light = 2'b00;
        endcase
    end

endmodule
''',
    "traffic_light_bloated.v": """// traffic_light_bloated.v
// Contains redundant states (RED_BACKUP and GREEN_HOLD) for DFA Minimization testing
module traffic_light_bloated (
    input  wire clk,
    input  wire rst,
    input  wire car_present,
    output reg  [1:0] light
);

    parameter RED        = 3'b000;
    parameter RED_BACKUP = 3'b001; // Duplicate of RED
    parameter GREEN      = 3'b010;
    parameter GREEN_HOLD = 3'b011; // Duplicate of GREEN
    parameter YELLOW     = 3'b100;

    reg [2:0] state, next_state;

    always @(posedge clk or posedge rst) begin
        if (rst)
            state <= RED;
        else
            state <= next_state;
    end

    always @(*) begin
        next_state = state;
        case (state)
            RED: begin
                if (car_present)
                    next_state = GREEN;
                else
                    next_state = RED_BACKUP;
            end
            RED_BACKUP: begin
                if (car_present)
                    next_state = GREEN_HOLD;
                else
                    next_state = RED;
            end
            GREEN: begin
                next_state = YELLOW;
            end
            GREEN_HOLD: begin
                next_state = YELLOW;
            end
            YELLOW: begin
                if (car_present)
                    next_state = GREEN;
                else
                    next_state = RED;
            end
            default: next_state = RED;
        endcase
    end

    always @(*) begin
        case (state)
            RED:        light = 2'b00;
            RED_BACKUP: light = 2'b00;
            GREEN:      light = 2'b01;
            GREEN_HOLD: light = 2'b01;
            YELLOW:     light = 2'b10;
            default:    light = 2'b00;
        endcase
    end

endmodule""",

    # ------------------------------------------------------------------
    # 4. Elevator controller with a deliberate unreachable state
    #    and an incomplete transition table
    # ------------------------------------------------------------------
    "elevator_broken.v": r'''
// elevator_broken.v
// 4-floor elevator FSM that contains:
//   • an unreachable state (MAINTENANCE)
//   • a missing transition from FLOOR2 on btn_3
module elevator_broken (
    input  wire clk,
    input  wire rst,
    input  wire btn_1,      // call / go to floor 1
    input  wire btn_2,
    input  wire btn_3,
    input  wire btn_4,
    output reg  [1:0] floor_out,   // current floor indicator
    output reg  door_open
);

    // State encoding
    parameter FLOOR1      = 3'b000;
    parameter FLOOR2      = 3'b001;
    parameter FLOOR3      = 3'b010;
    parameter FLOOR4      = 3'b011;
    parameter MAINTENANCE = 3'b100;   // never reached from normal operation

    reg [2:0] state, next_state;

    always @(posedge clk or posedge rst) begin
        if (rst)
            state <= FLOOR1;
        else
            state <= next_state;
    end

    always @(*) begin
        next_state = state;
        case (state)
            FLOOR1: begin
                if (btn_2)      next_state = FLOOR2;
                else if (btn_3) next_state = FLOOR3;
                else if (btn_4) next_state = FLOOR4;
                else            next_state = FLOOR1;
            end
            FLOOR2: begin
                if (btn_1)      next_state = FLOOR1;
                // BUG: missing transition on btn_3
                else if (btn_4) next_state = FLOOR4;
                else            next_state = FLOOR2;
            end
            FLOOR3: begin
                if (btn_1)      next_state = FLOOR1;
                else if (btn_2) next_state = FLOOR2;
                else if (btn_4) next_state = FLOOR4;
                else            next_state = FLOOR3;
            end
            FLOOR4: begin
                if (btn_1)      next_state = FLOOR1;
                else if (btn_2) next_state = FLOOR2;
                else if (btn_3) next_state = FLOOR3;
                else            next_state = FLOOR4;
            end
            MAINTENANCE: begin
                // only way out is reset (unreachable in normal use)
                next_state = MAINTENANCE;
            end
            default: next_state = FLOOR1;
        endcase
    end

    // Moore outputs
    always @(*) begin
        floor_out = 2'b00;
        door_open = 1'b0;
        case (state)
            FLOOR1: begin floor_out = 2'b00; door_open = 1'b1; end
            FLOOR2: begin floor_out = 2'b01; door_open = 1'b1; end
            FLOOR3: begin floor_out = 2'b10; door_open = 1'b1; end
            FLOOR4: begin floor_out = 2'b11; door_open = 1'b1; end
            MAINTENANCE: begin
                floor_out = 2'b00;
                door_open = 1'b0;
            end
            default: ;
        endcase
    end

endmodule
''',
}


def list_samples() -> list:
    """Return the list of available sample filenames (always all 4)."""
    return list(SAMPLES.keys())


def get_sample(name: str) -> str:
    """Return the Verilog source of the named sample, or empty string."""
    return SAMPLES.get(name, "")