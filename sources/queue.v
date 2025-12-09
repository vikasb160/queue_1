`timescale 1ns/1ns
module queue #(
  parameter NUMS  = 10,
  parameter BITS  = 8,
  parameter VALID = 0,
  parameter READY = 0
)(
  input                   clock,
  input                   reset_n,

  // Slave (enqueue) side
  input      [BITS-1:0]   s_value,
  input                   s_valid,
  output                  s_ready,

  // Master (dequeue) side
  output     [BITS-1:0]   m_value,
  output                  m_valid,
  input                   m_ready
);

  // --------- Utility: clog2 replacement (for QIDX) ----------
  function integer clog2;
    input integer value;
    begin
      value = value - 1;
      for (clog2 = 0; value > 0; clog2 = clog2 + 1)
        value = value >> 1;
    end
  endfunction

  localparam integer QIDX = clog2(NUMS);   // NUMS must be >= 2

  // --------- Queue storage & indices ----------
  reg [BITS-1:0]          q_queue [0:NUMS-1];
  reg [QIDX-1:0]          q_m_idx;
  reg [QIDX-1:0]          q_s_idx;

  wire [QIDX-1:0]         q_m_inc;
  wire [QIDX-1:0]         q_s_inc;

  // Wider sums for wrap calculation
  wire [QIDX:0]           sum_m;
  wire [QIDX:0]           sum_s;

  integer                 i;

  // Wrap-around arithmetic (equivalent to original wrap())
  assign sum_m = q_m_idx + (m_valid & m_ready);
  assign sum_s = q_s_idx + (s_valid & s_ready);

  assign q_m_inc = (sum_m < NUMS) ? sum_m[QIDX-1:0] : {QIDX{1'b0}};
  assign q_s_inc = (sum_s < NUMS) ? sum_s[QIDX-1:0] : {QIDX{1'b0}};

  // --------- Output nets and internal regs ----------
  wire [BITS-1:0]         m_value_w;
  wire                    m_valid_w;
  wire                    s_ready_w;

  reg  [BITS-1:0]         m_value_r;
  reg                     m_valid_r;
  reg                     s_ready_r;

  assign m_value = m_value_w;
  assign m_valid = m_valid_w;
  assign s_ready = s_ready_w;

  // --------- Main storage and index update ----------
  always @(posedge clock or negedge reset_n) begin
    if (!reset_n) begin
      for (i = 0; i < NUMS; i = i + 1) begin
        q_queue[i] <= {BITS{1'b0}};
      end
      q_s_idx <= {QIDX{1'b0}};
      q_m_idx <= {QIDX{1'b0}};
    end
    else begin
      if (s_valid & s_ready_w) begin
        q_queue[q_s_idx] <= s_value;
      end
      q_s_idx <= q_s_inc;
      q_m_idx <= q_m_inc;
    end
  end

  // --------- Behavior variants based on VALID / READY ---------
  generate
    // VALID == 0, READY == 0  (purely combinational outputs)
    if (VALID == 0 && READY == 0) begin : gen_v0r0
      wire bypass;

      assign bypass    = s_valid & (q_m_idx == q_s_idx);
      assign s_ready_w = (q_m_idx != (q_s_idx + 1'b1));

      assign m_value_w = bypass ? s_value : q_queue[q_m_idx];
      assign m_valid_w = bypass | (q_m_idx != q_s_idx);
    end

    // VALID == 1, READY == 0  (registered m_value/m_valid; comb s_ready)
    if (VALID == 1 && READY == 0) begin : gen_v1r0
      wire bypass;

      assign bypass    = s_valid & (q_m_inc == q_s_idx);
      assign s_ready_w = (q_m_idx != (q_s_idx + 1'b1));

      always @(posedge clock or negedge reset_n) begin
        if (!reset_n) begin
          m_value_r <= {BITS{1'b0}};
          m_valid_r <= 1'b0;
        end
        else begin
          m_value_r <= bypass ? s_value : q_queue[q_m_inc];
          m_valid_r <= (q_m_inc != q_s_inc);
        end
      end

      assign m_value_w = m_value_r;
      assign m_valid_w = m_valid_r;
    end

    // VALID == 1, READY == 1  (all registered)
    if (VALID == 1 && READY == 1) begin : gen_v1r1
      wire bypass;

      assign bypass = s_valid & (q_m_inc == q_s_idx);

      always @(posedge clock or negedge reset_n) begin
        if (!reset_n) begin
          s_ready_r <= 1'b0;
          m_value_r <= {BITS{1'b0}};
          m_valid_r <= 1'b0;
        end
        else begin
          s_ready_r <= (q_m_inc != (q_s_inc + 1'b1));
          m_value_r <= bypass ? s_value : q_queue[q_m_inc];
          m_valid_r <= (q_m_inc != q_s_inc);
        end
      end

      assign s_ready_w = s_ready_r;
      assign m_value_w = m_value_r;
      assign m_valid_w = m_valid_r;
    end
  endgenerate

endmodule
