"use client";

import { useState, type ComponentProps } from "react";
import { Icon } from "./icons";

/** A password box with a button to show or hide what was typed. */
export function PasswordField({ label, hint, id, ...input }: { label: string; hint?: string; id: string } & ComponentProps<"input">) {
  const [shown, setShown] = useState(false);
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      <div className="relative">
        <Icon name="lock" className="field-icon" />
        <input {...input} id={id} type={shown ? "text" : "password"} className="field px-11"
          autoCapitalize="none" spellCheck={false} aria-describedby={hint ? `${id}-hint` : undefined} />
        <button type="button" onClick={() => setShown(!shown)}
          aria-label={`${shown ? "Hide" : "Show"} ${label.toLowerCase()}`} title={shown ? "Hide" : "Show"}
          className="absolute inset-y-0 right-0 grid w-11 place-items-center rounded-lg text-soft hover:text-leaf">
          <Icon name={shown ? "eyeOff" : "eye"} />
        </button>
      </div>
      {hint && <p id={`${id}-hint`} className="mt-1 text-sm text-soft">{hint}</p>}
    </div>
  );
}
