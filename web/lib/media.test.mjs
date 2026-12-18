// Run with `npm test` (node --test; Node strips the TypeScript types).
import assert from "node:assert/strict";
import { test } from "node:test";
import { MAX_STICKERS, parseMedia, placeStickers, SLOTS } from "./media.ts";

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

test("placeStickers is stable, stays on the slots and caps at eight with a +N", () => {
  const cat = ["a", "b", "c", "d", "e", "f"];
  const counts = { a: 5, b: 4, c: 3, d: 0, e: 1, f: 0 };
  const one = placeStickers("post:1", cat, counts, ["b"]);
  const two = placeStickers("post:1", cat, counts, ["b"]);
  assert.deepEqual(one, two);
  assert.equal(one.placed.length, MAX_STICKERS);
  assert.equal(one.more, 5);
  assert.equal(one.placed.find((p) => p.id === "b").mine, true);
  // a count change must not move the first sticker of another reaction
  const moved = placeStickers("post:1", cat, { ...counts, c: 0, e: 4 }, []);
  assert.deepEqual(moved.placed.find((p) => p.id === "a" && p.n === 0).x, one.placed.find((p) => p.id === "a" && p.n === 0).x);
  for (const p of one.placed.filter((p) => p.n === 0)) assert.ok(SLOTS.some(([x, y]) => x === p.x && y === p.y));
  assert.equal(placeStickers("post:1", cat, {}, []).placed.length, 0);
});
