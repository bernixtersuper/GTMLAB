// Run with `npm test` (node --test; Node strips the TypeScript types).
import assert from "node:assert/strict";
import { test } from "node:test";
import { parseMedia, timeAgo, topReactions } from "./media.ts";

test("parseMedia embeds YouTube in every link shape through youtube-nocookie", () => {
  for (const u of ["https://www.youtube.com/watch?v=aircAruvnKk", "https://youtu.be/aircAruvnKk", "https://youtube.com/shorts/aircAruvnKk", "https://www.youtube.com/embed/aircAruvnKk"]) {
    const m = parseMedia(u);
    assert.equal(m.platform, "youtube");
    assert.match(m.embed, /^https:\/\/www\.youtube-nocookie\.com\/embed\/aircAruvnKk/);
    assert.equal(m.poster, "https://i.ytimg.com/vi/aircAruvnKk/hqdefault.jpg");
  }
  assert.equal(parseMedia("https://youtube.com/shorts/aircAruvnKk").tall, true);
});

test("parseMedia maps Vimeo, Instagram and TikTok to their embed URLs", () => {
  assert.equal(parseMedia("https://vimeo.com/76979871").embed, "https://player.vimeo.com/video/76979871");
  assert.equal(parseMedia("https://www.instagram.com/reel/C0abcdEFGhi/").embed, "https://www.instagram.com/reel/C0abcdEFGhi/embed");
  assert.equal(parseMedia("https://www.instagram.com/p/C0abcdEFGhi/?igsh=x").embed, "https://www.instagram.com/p/C0abcdEFGhi/embed");
  assert.equal(parseMedia("https://www.tiktok.com/@gtmlab/video/7300000000000000000").embed, "https://www.tiktok.com/embed/v2/7300000000000000000");
});

test("parseMedia falls back to a link card for LinkedIn, unknown hosts and non-https links", () => {
  assert.equal(parseMedia("https://www.linkedin.com/posts/x").embed, null);
  assert.equal(parseMedia("https://example.com/a").platform, "other");
  assert.equal(parseMedia("https://vm.tiktok.com/abc/").embed, null);
  assert.equal(parseMedia("http://youtu.be/aircAruvnKk").embed, null);
  assert.equal(parseMedia("javascript:alert(1)"), null);
  assert.equal(parseMedia(""), null);
});

test("topReactions lists the most given first, caps at three and counts the rest", () => {
  const cat = ["a", "b", "c", "d", "e"];
  const r = topReactions(cat, { a: 1, b: 5, c: 5, d: 0, e: 2 }, ["e"]);
  assert.deepEqual(r.top.map((x) => x.id), ["b", "c", "e"]);
  assert.equal(r.top[2].mine, true);
  assert.equal(r.more, 1);
  assert.deepEqual(topReactions(cat, {}, []), { top: [], more: 0 });
});

test("timeAgo says how long ago in Spanish", () => {
  const now = Date.parse("2026-12-18T12:00:00Z");
  const ago = (ms) => timeAgo(new Date(now - ms).toISOString(), now);
  assert.equal(ago(10_000), "recién");
  assert.equal(ago(5 * 60_000), "hace 5 min");
  assert.equal(ago(2 * 3_600_000), "hace 2 h");
  assert.equal(ago(3 * 86_400_000), "hace 3 d");
  assert.equal(ago(-60_000), "recién");
});
