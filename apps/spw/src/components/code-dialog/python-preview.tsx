export function PythonPreview({ code }: { code: string }) {
  const source = code.trimEnd();
  const chunks = source.split(
    /(#[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b(?:async|await|def|for|from|import|as|if|elif|else|try|except|finally|in|while|return|raise|pass|break|continue|and|or|not|is)\b|\b(?:True|False|None|\d+(?:\.\d+)?)\b)/g,
  );

  return (
    <div
      tabIndex={0}
      aria-label="Código Python, somente leitura"
      className="min-h-0 overflow-auto overscroll-contain bg-[var(--python-surface)] font-mono text-sm leading-6 outline-none focus-visible:ring-1 focus-visible:ring-inset focus-visible:ring-[var(--python-literal)]"
    >
      <div className="flex min-w-max">
        <pre
          aria-hidden="true"
          className="sticky left-0 select-none border-r border-[var(--python-border)] bg-[var(--python-surface)] px-3 py-4 text-right text-[var(--python-muted)]"
        >
          {source
            .split("\n")
            .map((_, index) => index + 1)
            .join("\n")}
        </pre>
        <pre className="px-4 py-4 text-[var(--python-foreground)]">
          <code>
            {chunks.map((chunk, index) =>
              index % 2 === 0 ? (
                chunk
              ) : (
                <span
                  key={index}
                  className={
                    chunk.startsWith("#")
                      ? "text-[var(--python-muted)]"
                      : /^["']/.test(chunk)
                        ? "text-[var(--python-string)]"
                        : /^(?:\d|True$|False$|None$)/.test(chunk)
                          ? "text-[var(--python-literal)]"
                          : "text-[var(--python-keyword)]"
                  }
                >
                  {chunk}
                </span>
              ),
            )}
          </code>
        </pre>
      </div>
    </div>
  );
}
