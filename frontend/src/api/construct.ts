type Fields = Record<string, unknown>;

const singleQubitGates = new Map([
  ["hadamard", "h"], ["x", "x"], ["y", "y"], ["z", "z"],
  ["s", "s"], ["s_inv", "sdg"], ["t", "t"], ["t_inv", "tdg"],
]);

function isRecord(value: unknown): value is Fields {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function isConstructCircuit(value: unknown): boolean {
  return isRecord(value) && value.record_type === "psiquantum.circuit";
}

export function constructToQasm(document: unknown): string {
  if (!isRecord(document) || !isConstructCircuit(document) || !Array.isArray(document.operations)) {
    throw new Error("Expected a PsiQuantum Circuit Designer .circuit file.");
  }
  if (document.record_format !== undefined && document.record_format !== 2) {
    throw new Error("This Circuit Designer file version is unsupported.");
  }

  const registers = new Map<string, { start: number; size: number }>();
  const instructions: string[] = [];
  let width = 0;

  function resolve(selection: unknown, id: string): number[] {
    if (typeof selection !== "string") {
      throw new Error(`Operation "${id}" needs explicit qubit targets.`);
    }
    const qubits: number[] = [];
    for (const token of selection.split(",")) {
      const match = /^([\w-]+)(?:\[(\d+)\])?$/.exec(token.trim());
      const register = match && registers.get(match[1]);
      if (!register || !match) {
        throw new Error(`Operation "${id}" has an unsupported register selection "${token.trim()}".`);
      }
      if (match[2] === undefined) {
        for (let i = 0; i < register.size; i++) qubits.push(register.start + i);
      } else {
        const index = Number(match[2]);
        if (index >= register.size) throw new Error(`Operation "${id}" selects a rail outside its register.`);
        qubits.push(register.start + index);
      }
    }
    return qubits;
  }

  const wire = (index: number) => `q[${index}]`;

  function visit(operations: unknown[], depth: number) {
    if (depth > 32) throw new Error("Circuit Designer groups are nested too deeply.");
    for (const node of operations) {
      if (!isRecord(node) || typeof node.id !== "string") {
        throw new Error("Circuit Designer contains an invalid operation.");
      }
      const { id, type } = node;
      if (type === "register") {
        const size = node.size ?? 1;
        if (typeof size !== "number" || !Number.isSafeInteger(size) || size < 1 || width + size > 4096 ||
            registers.has(id) || !/^[\w-]+$/.test(id) || node.children || node.controlled_by || node.rail_names) {
          throw new Error(`Register "${id}" must have a fixed size and use numbered qubit rails.`);
        }
        registers.set(id, { start: width, size });
        width += size;
      } else if (type === "column" || type === "group" || type === "routine") {
        if (node.controlled_by || !Array.isArray(node.children) || (type === "routine" && node.children.length === 0)) {
          throw new Error(`Cannot import Circuit Designer ${type} "${id}".`);
        }
        visit(node.children, depth + 1);
      } else if (type === "label" || type === "separator") {
        if (node.children || String(node.tags ?? "").includes("ellipsis")) {
          throw new Error(`Diagram element "${id}" may stand for omitted operations.`);
        }
      } else if (type === "gate") {
        const gate = typeof node.gate_type === "string" ? node.gate_type : "";
        if (node.children || (node.parameters != null &&
            (!isRecord(node.parameters) || Object.keys(node.parameters).length > 0))) {
          throw new Error(`Gate "${id}" has unsupported parameters or child operations.`);
        }
        const targets = resolve(node.input_registers, id);
        const controls = node.controlled_by == null || node.controlled_by === "" ? [] : resolve(node.controlled_by, id);
        const operands = [...controls, ...targets];
        if (new Set(operands).size !== operands.length) throw new Error(`Gate "${id}" uses the same qubit more than once.`);

        if (gate === "swap" && controls.length === 0 && targets.length === 2) {
          instructions.push(`swap ${targets.map(wire).join(",")};`);
        } else if ((gate === "cnot" || gate === "x") && controls.length >= 1 && controls.length <= 2) {
          for (const target of targets) {
            instructions.push(`${controls.length === 1 ? "cx" : "ccx"} ${[...controls, target].map(wire).join(",")};`);
          }
        } else if (controls.length === 1 && ["hadamard", "y", "z"].includes(gate)) {
          for (const target of targets) {
            instructions.push(`c${singleQubitGates.get(gate)} ${[controls[0], target].map(wire).join(",")};`);
          }
        } else if (controls.length === 0 && singleQubitGates.has(gate)) {
          for (const target of targets) instructions.push(`${singleQubitGates.get(gate)} ${wire(target)};`);
        } else {
          throw new Error(`Circuit Designer gate "${id}" (${gate || "unknown"}) has no supported OpenQASM mapping.`);
        }
      } else {
        throw new Error(`Circuit Designer operation "${id}" has unsupported type "${String(type)}".`);
      }
    }
  }

  visit(document.operations, 0);
  if (!instructions.length) throw new Error("The Circuit Designer file contains no executable gates.");
  return ["OPENQASM 2.0;", 'include "qelib1.inc";', `qreg q[${width}];`, ...instructions].join("\n");
}
