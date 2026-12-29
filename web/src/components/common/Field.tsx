import {
  forwardRef,
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";
import { cx } from "./cx";

interface FieldOwnProps {
  label: ReactNode;
  /** Help under the field, linked by aria-describedby. */
  hint?: ReactNode;
  /** Error under the field: sets aria-invalid and is announced. */
  error?: ReactNode;
  /** Adds a star after the label and the required attribute. */
  required?: boolean;
  /** Class of the wrapper. */
  className?: string;
}

interface FieldShellProps extends FieldOwnProps {
  id: string;
  hintId: string;
  errorId: string;
  children: ReactNode;
}

function FieldShell({ id, hintId, errorId, label, hint, error, required, className, children }: FieldShellProps) {
  return (
    <div className={cx("font-ui", className)}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold text-ui-text-label">
        {label}
        {required && (
          <span className="ml-1 text-ui-primary" aria-hidden="true">
            *
          </span>
        )}
      </label>
      {children}
      {hint && !error && (
        <p id={hintId} className="mt-1 text-xs text-ui-text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="mt-1 text-xs font-medium text-ui-danger">
          {error}
        </p>
      )}
    </div>
  );
}

function useFieldIds(idProp: string | undefined, hint: ReactNode, error: ReactNode) {
  const generated = useId();
  const id = idProp ?? generated;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = error ? errorId : hint ? hintId : undefined;
  return { id, hintId, errorId, describedBy };
}

const controlClasses = (error: ReactNode) =>
  cx(
    "block w-full min-h-target rounded-ui border bg-ui-surface-muted px-4 py-2.5 text-base text-ui-text sm:text-sm",
    "placeholder:text-ui-text-muted focus:bg-ui-surface focus:outline-none focus:ring-2",
    "disabled:cursor-not-allowed disabled:opacity-60",
    error
      ? "border-ui-danger focus:border-ui-danger focus:ring-ui-danger/20"
      : "border-ui-border-strong focus:border-ui-primary focus:ring-ui-primary/20",
  );

export interface TextFieldProps extends FieldOwnProps, Omit<InputHTMLAttributes<HTMLInputElement>, "className"> {}

/** Text input (text, email, number, date…). 16 px text on a phone, so iOS does not zoom. */
export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, hint, error, required, className, id: idProp, ...rest },
  ref,
) {
  const { id, hintId, errorId, describedBy } = useFieldIds(idProp, hint, error);
  return (
    <FieldShell {...{ id, hintId, errorId, label, hint, error, required, className }}>
      <input
        ref={ref}
        id={id}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={controlClasses(error)}
        {...rest}
      />
    </FieldShell>
  );
});

export interface TextAreaProps extends FieldOwnProps, Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "className"> {}

export const TextArea = forwardRef<HTMLTextAreaElement, TextAreaProps>(function TextArea(
  { label, hint, error, required, className, id: idProp, rows = 4, ...rest },
  ref,
) {
  const { id, hintId, errorId, describedBy } = useFieldIds(idProp, hint, error);
  return (
    <FieldShell {...{ id, hintId, errorId, label, hint, error, required, className }}>
      <textarea
        ref={ref}
        id={id}
        rows={rows}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cx(controlClasses(error), "resize-y")}
        {...rest}
      />
    </FieldShell>
  );
});

export interface SelectOption {
  value: string;
  label: string;
}

export interface SelectProps extends FieldOwnProps, Omit<SelectHTMLAttributes<HTMLSelectElement>, "className"> {
  options: SelectOption[];
  /** First empty choice, for example « Tous ». */
  placeholder?: string;
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { label, hint, error, required, className, id: idProp, options, placeholder, ...rest },
  ref,
) {
  const { id, hintId, errorId, describedBy } = useFieldIds(idProp, hint, error);
  return (
    <FieldShell {...{ id, hintId, errorId, label, hint, error, required, className }}>
      <select
        ref={ref}
        id={id}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={controlClasses(error)}
        {...rest}
      >
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </FieldShell>
  );
});

export interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "className"> {
  label: ReactNode;
  hint?: ReactNode;
  error?: ReactNode;
  className?: string;
}

/** Checkbox whose whole line (44 px high) is clickable. */
export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox(
  { label, hint, error, className, id: idProp, ...rest },
  ref,
) {
  const { id, hintId, errorId, describedBy } = useFieldIds(idProp, hint, error);
  return (
    <div className={cx("font-ui", className)}>
      <label htmlFor={id} className="flex min-h-target cursor-pointer items-center gap-3 text-sm text-ui-text">
        <input
          ref={ref}
          id={id}
          type="checkbox"
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className="h-5 w-5 shrink-0 rounded border-ui-border-strong accent-[rgb(var(--ui-primary))]"
          {...rest}
        />
        <span>{label}</span>
      </label>
      {hint && !error && (
        <p id={hintId} className="ml-8 text-xs text-ui-text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="ml-8 text-xs font-medium text-ui-danger">
          {error}
        </p>
      )}
    </div>
  );
});
