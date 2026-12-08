import type { ReactNode } from "react";

// Assistant replies are markdown-ish text. Render just what the assistant
// actually produces — links, images, bold — as React elements (never raw
// HTML), so a link like [💬 WhatsApp ל-מיטל](https://wa.me/…) becomes one
// tappable button instead of a long encoded URL.

// URL part allows one level of balanced parentheses (e.g. "...(14:00)").
const TOKEN = /(!?)\[([^\]\n]*)\]\(((?:[^()\s]|\([^()\s]*\))+)\)|(https?:\/\/[^\s)<>]+)|\*\*([^*\n]+)\*\*/g;

function safeHref(url: string): string | null {
  if (url.startsWith("/api/")) return url;
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

function host(url: string): string {
  try {
    return new URL(url).host.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function Link({ href, children }: { href: string; children: ReactNode }) {
  const isWhatsApp = /^https:\/\/(wa\.me|api\.whatsapp\.com)\//.test(href);
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={
        isWhatsApp
          ? "my-1 inline-flex items-center gap-1 rounded-full bg-emerald-600 px-3 py-1 font-medium text-white no-underline hover:bg-emerald-500"
          : "break-words text-indigo-300 underline underline-offset-2 hover:text-indigo-200"
      }
    >
      {children}
    </a>
  );
}

export function MessageText({ text }: { text: string }) {
  const out: ReactNode[] = [];
  let last = 0;
  let key = 0;
  for (const m of text.matchAll(TOKEN)) {
    const start = m.index ?? 0;
    if (start > last) out.push(text.slice(last, start));
    const [whole, bang, label, target, bare, bold] = m;
    if (bold !== undefined) {
      out.push(<strong key={key++}>{bold}</strong>);
    } else if (bare !== undefined) {
      const href = safeHref(bare);
      out.push(href ? <Link key={key++} href={href}>{host(bare)} ↗</Link> : bare);
    } else {
      const href = safeHref(target);
      if (!href) {
        out.push(whole);
      } else if (bang) {
        out.push(
          <img key={key++} src={href} alt={label} loading="lazy"
            className="my-2 block max-h-80 max-w-full rounded-lg" />,
        );
      } else {
        out.push(<Link key={key++} href={href}>{label || host(target)}</Link>);
      }
    }
    last = start + whole.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return <>{out}</>;
}
