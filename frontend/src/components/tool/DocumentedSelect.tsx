import { ChevronDown } from "lucide-react";
import { useId, useRef } from "react";

type Choice<Value extends string> = {
  value: Value;
  label: string;
  docsHref?: string;
  disabled?: boolean;
};

export function DocumentedSelect<Value extends string>({
  label,
  value,
  choices,
  onChange,
}: {
  label: string;
  value: Value;
  choices: Choice<Value>[];
  onChange: (value: Value) => void;
}) {
  const labelId = useId();
  const details = useRef<HTMLDetailsElement>(null);
  const summary = useRef<HTMLElement>(null);
  const selected = choices.find((choice) => choice.value === value);

  function close(returnFocus = false) {
    if (details.current) details.current.open = false;
    if (returnFocus) summary.current?.focus();
  }

  return (
    <div className="field documented-select">
      <span id={labelId}>{label}</span>
      <details
        ref={details}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) close();
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape" && details.current?.open) {
            event.preventDefault();
            close(true);
          }
        }}
      >
        <summary ref={summary} aria-label={`${label}: ${selected?.label ?? "Unavailable"}`}>
          <span>{selected?.label ?? "Unavailable"}</span>
          <ChevronDown size={16} aria-hidden="true" />
        </summary>
        <ul aria-labelledby={labelId}>
          {choices.map((choice) => (
            <li key={choice.value}>
              <button
                type="button"
                className="secondary"
                aria-pressed={choice.value === value}
                disabled={choice.disabled}
                onClick={() => {
                  onChange(choice.value);
                  close(true);
                }}
              >
                {choice.label}
              </button>
              {choice.docsHref ? (
                <a href={choice.docsHref} aria-label={`Read about ${choice.label}`}>Guide</a>
              ) : null}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
