import { describe, expect, it } from "vitest";
import { constructToQasm } from "./construct";

const designerFile = {
  record_type: "psiquantum.circuit",
  record_format: 2,
  operations: [
    { id: "r1", type: "register", size: 2 },
    { id: "h1", type: "gate", gate_type: "hadamard", input_registers: "r1[0]" },
    { id: "cx1", type: "gate", gate_type: "cnot", input_registers: "r1[1]", controlled_by: "r1[0]" },
  ],
};

describe("Circuit Designer import", () => {
  it("preserves gate order and the direction of a controlled gate", () => {
    expect(constructToQasm(designerFile)).toBe(
      'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nh q[0];\ncx q[0],q[1];',
    );
  });

  it("rejects an opaque routine instead of silently dropping it", () => {
    expect(() => constructToQasm({
      ...designerFile,
      operations: [...designerFile.operations, { id: "oracle", type: "routine" }],
    })).toThrow(/routine.*oracle/);
  });

  it("rejects negative controls and out-of-bounds rails", () => {
    const [register, , cx] = designerFile.operations;
    expect(() => constructToQasm({
      ...designerFile, operations: [register, { ...cx, controlled_by: "!r1[0]" }],
    })).toThrow(/unsupported register selection/);
    expect(() => constructToQasm({
      ...designerFile, operations: [register, { ...cx, input_registers: "r1[2]" }],
    })).toThrow(/outside its register/);
  });
});
