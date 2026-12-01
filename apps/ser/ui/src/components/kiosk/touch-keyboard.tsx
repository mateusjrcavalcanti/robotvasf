"use client";

import { Delete } from "lucide-react";

import { cn } from "../../lib/utils";

const ROWS = [
  ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
  ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
  ["a", "s", "d", "f", "g", "h", "j", "k", "l"],
  ["z", "x", "c", "v", "b", "n", "m", "-", "_"],
];

export function TouchKeyboard({
  onKey,
  shift,
  onToggleShift,
}: {
  onKey: (key: string) => void;
  shift: boolean;
  onToggleShift: () => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      {ROWS.map((row, ri) => (
        <div key={ri} className="flex justify-center gap-1">
          {row.map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => onKey(shift ? k.toUpperCase() : k)}
              className="bg-secondary/80 active:bg-primary/30 flex size-9 items-center justify-center rounded-lg text-sm font-medium transition active:scale-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              {shift ? k.toUpperCase() : k}
            </button>
          ))}
        </div>
      ))}
      <div className="flex justify-center gap-1">
        <button
          type="button"
          onClick={onToggleShift}
          className={cn(
            "flex h-9 w-14 items-center justify-center rounded-lg text-sm font-medium transition active:scale-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
            shift ? "bg-primary text-primary-foreground" : "bg-secondary/80",
          )}
        >
          Shift
        </button>
        <button
          type="button"
          onClick={() => onKey("@")}
          className="bg-secondary/80 active:bg-primary/30 flex size-9 items-center justify-center rounded-lg transition active:scale-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          @
        </button>
        <button
          type="button"
          onClick={() => onKey(".")}
          className="bg-secondary/80 active:bg-primary/30 flex size-9 items-center justify-center rounded-lg transition active:scale-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          .
        </button>
        <button
          type="button"
          onClick={() => onKey(" ")}
          className="bg-secondary/80 active:bg-primary/30 flex h-9 w-16 items-center justify-center rounded-lg text-sm font-medium transition active:scale-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Espaco
        </button>
        <button
          type="button"
          onClick={() => onKey("BACKSPACE")}
          className="bg-secondary/80 active:bg-primary/30 flex size-9 items-center justify-center rounded-lg transition active:scale-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          <Delete className="size-4" aria-hidden />
        </button>
      </div>
    </div>
  );
}
