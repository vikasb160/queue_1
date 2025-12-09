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

endmodule
