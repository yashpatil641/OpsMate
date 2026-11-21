"use client";

import React from "react";

/**
 * Pure React safe Markdown renderer (no raw HTML injection).
 * Styled for dark obsidian surfaces with mint-emerald code/heading emphasis.
 */
function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
      return (
        <code
          key={idx}
          className="rounded border border-[#22342E] bg-[#070E0B] px-1.5 py-0.5 font-mono text-[0.84em] text-[#7CFFD9]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-[#F4F8F6]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export function MarkdownText({ content }: { content: string }) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];
  let inCode = false;
  let codeLines: string[] = [];

  const flushList = (keyPrefix: number) => {
    if (listItems.length > 0) {
      blocks.push(
        <ul
          key={`ul-${keyPrefix}`}
          className="my-2 list-disc space-y-1.5 pl-5 text-[#C5D1CC] marker:text-[#2CE5B5]"
        >
          {listItems.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInline(item)}
            </li>
          ))}
        </ul>
      );
      listItems = [];
    }
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trimEnd();
    if (line.trim().startsWith("```")) {
      flushList(idx);
      if (inCode) {
        blocks.push(
          <pre
            key={`code-${idx}`}
            className="my-2.5 overflow-x-auto rounded-lg border border-[#1E2C27] bg-[#060A08] p-3.5 font-mono text-xs text-[#D6E3DE]"
          >
            <code>{codeLines.join("\n")}</code>
          </pre>
        );
        codeLines = [];
        inCode = false;
      } else {
        inCode = true;
      }
      return;
    }

    if (inCode) {
      codeLines.push(rawLine);
      return;
    }

    const trimmed = line.trim();
    if (!trimmed) {
      flushList(idx);
      return;
    }

    if (trimmed.startsWith("### ")) {
      flushList(idx);
      blocks.push(
        <h4 key={`h3-${idx}`} className="mt-3.5 mb-1 text-sm font-medium tracking-tight text-[#EEF3F1]">
          {renderInline(trimmed.slice(4))}
        </h4>
      );
      return;
    }

    if (trimmed.startsWith("## ") || trimmed.startsWith("# ")) {
      flushList(idx);
      const text = trimmed.replace(/^#{1,2}\s+/, "");
      blocks.push(
        <h3 key={`h2-${idx}`} className="mt-3.5 mb-1.5 text-base font-medium tracking-tight text-[#F3F7F5]">
          {renderInline(text)}
        </h3>
      );
      return;
    }

    const bulletMatch = trimmed.match(/^[-*]\s+(.*)$/);
    const numMatch = trimmed.match(/^\d+\.\s+(.*)$/);
    if (bulletMatch) {
      listItems.push(bulletMatch[1]);
      return;
    }
    if (numMatch) {
      flushList(idx);
      blocks.push(
        <p key={`num-${idx}`} className="my-1.5 leading-relaxed text-[#C5D1CC]">
          {renderInline(trimmed)}
        </p>
      );
      return;
    }

    flushList(idx);
    blocks.push(
      <p key={`p-${idx}`} className="my-1.5 leading-relaxed text-[#C5D1CC]">
        {renderInline(trimmed)}
      </p>
    );
  });

  flushList(lines.length);
  return <div className="space-y-1 text-sm">{blocks}</div>;
}
