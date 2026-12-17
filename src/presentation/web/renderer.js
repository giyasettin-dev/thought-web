/** 60fps HTML5 Canvas renderer — Industrial E-Ink / Hardware Instrument. */

const BG_COLOR = "#26282a";
const RECESSED = "#1d1f21";
const CARD_FACE = "#2f3235";
const CARD_ACTIVE = "#363a3e";
const INK = "#e6e8eb";
const INK_MUTED = "#8d929a";
const LINE_IDLE = "#5a5f67";
const BORDER_IDLE = "#42464c";
const LED_OFF = "#4d5158";
const LED_AMBER = "#f59e0b";
const LED_GREEN = "#22c55e";
const LED_RED = "#ef4444";

function formatDeadlineBadge(deadlineIso) {
  if (!deadlineIso) return null;
  const targetMs = Date.parse(deadlineIso);
  if (Number.isNaN(targetMs)) return null;
  const diffSec = (targetMs - Date.now()) / 1000;
  if (diffSec <= 0) return { label: "OVERDUE", urgency: "red" };
  const hours = diffSec / 3600;
  if (hours <= 6) {
    const label = hours < 1 ? `${Math.max(1, Math.round(diffSec / 60))}M` : `${Math.ceil(hours)}H`;
    return { label, urgency: "red" };
  }
  if (hours <= 24) {
    return { label: `${Math.ceil(hours)}H`, urgency: "amber" };
  }
  const days = Math.ceil(hours / 24);
  return { label: `${days}D`, urgency: days <= 7 ? "amber" : "normal" };
}

const SANS_FONT = '"DM Sans", -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif';
const MONO_FONT = '"Berkeley Mono", "Geist Mono", "SF Mono", ui-monospace, Menlo, monospace';

function clamp(v, min, max) {
  return Math.max(min, Math.min(max, v));
}

function rgba(r, g, b, a) {
  return `rgba(${r}, ${g}, ${b}, ${a})`;
}

/** World-space card width & height derived from node radius (depth * custom weight). */
export function getCardWorldDimensions(thought, flipProgress = 0) {
  const r = thought.radius || 44;
  const baseW = r * 3.8;
  const baseH = r * 2.05;
  const backExpand = clamp((flipProgress - 0.5) * 2, 0, 1);
  return {
    w: baseW * (1 + 0.22 * backExpand),
    h: baseH * (1 + 0.55 * backExpand),
  };
}

/** Ray-rectangle boundary distance from center along unit vector (ux, uy). */
function rectBoundaryDistance(halfW, halfH, ux, uy) {
  const tx = Math.abs(ux) > 1e-6 ? halfW / Math.abs(ux) : Infinity;
  const ty = Math.abs(uy) > 1e-6 ? halfH / Math.abs(uy) : Infinity;
  return Math.min(tx, ty);
}

/** Semantic visibility ramps smoothly from 0 -> 1 as screen size grows. */
export function nodeVisibility(thought, zoom) {
  const sr = thought.radius * zoom;
  if (thought.depth === 0) {
    return clamp((sr - 1.5) / 5.0, 0.42, 1);
  }
  return clamp((sr - 2.4) / 7.5, 0, 1);
}

export class CanvasRenderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this._flipProgress = new Map(); // thoughtId -> 0..1
    this._lastNow = performance.now();
  }

  getFlipProgress(id) {
    return this._flipProgress.get(id) || 0;
  }

  render(state, viewport) {
    const now = performance.now();
    const dt = Math.min(0.05, Math.max(0.001, (now - this._lastNow) / 1000));
    this._lastNow = now;

    // Smoothly animate card flip (~240ms)
    const activeFlippedId = state.flippedId || null;
    const speed = 1 / 0.24;
    const activeIds = new Set(state.thoughts.map((t) => t.id));
    for (const id of this._flipProgress.keys()) {
      if (!activeIds.has(id)) this._flipProgress.delete(id);
    }
    for (const t of state.thoughts) {
      const target = t.id === activeFlippedId ? 1 : 0;
      const cur = this._flipProgress.get(t.id) || 0;
      if (Math.abs(target - cur) > 0.001) {
        const next =
          cur + Math.sign(target - cur) * Math.min(Math.abs(target - cur), dt * speed);
        this._flipProgress.set(t.id, next);
      } else if (target === 0 && cur !== 0) {
        this._flipProgress.delete(t.id);
      }
    }

    const ctx = this.ctx;
    const dpr = window.devicePixelRatio || 1;
    const w = viewport.width;
    const h = viewport.height;

    if (
      this.canvas.width !== Math.floor(w * dpr) ||
      this.canvas.height !== Math.floor(h * dpr)
    ) {
      this.canvas.width = Math.floor(w * dpr);
      this.canvas.height = Math.floor(h * dpr);
    }

    ctx.save();
    ctx.scale(dpr, dpr);

    // 1. Matte concrete E-Ink surface
    ctx.fillStyle = BG_COLOR;
    ctx.fillRect(0, 0, w, h);

    this._drawCalibrationDots(ctx, viewport);

    const byId = new Map(state.thoughts.map((t) => [t.id, t]));
    const childCountById = new Map();
    const hiddenChildrenById = new Map();
    const rootIndexById = new Map();
    let rootCounter = 1;

    for (const t of state.thoughts) {
      if (t.depth === 0) {
        rootIndexById.set(t.id, String(rootCounter++).padStart(2, "0"));
      }
      if (t.parentId) {
        childCountById.set(t.parentId, (childCountById.get(t.parentId) || 0) + 1);
        if (nodeVisibility(t, viewport.zoom) < 0.35) {
          hiddenChildrenById.set(
            t.parentId,
            (hiddenChildrenById.get(t.parentId) || 0) + 1
          );
        }
      }
    }

    // 2. Cross-Links (dashed graphite instrument traces)
    for (const link of state.crossLinks) {
      const a = byId.get(link.sourceId);
      const b = byId.get(link.targetId);
      if (!a || !b) continue;
      const alpha = Math.min(
        nodeVisibility(a, viewport.zoom),
        nodeVisibility(b, viewport.zoom)
      );
      if (alpha <= 0.04) continue;
      const isHighlighted =
        state.selectedId === a.id ||
        state.selectedId === b.id ||
        state.hoveredId === a.id ||
        state.hoveredId === b.id;
      this._drawCrossLink(ctx, viewport, a, b, alpha, isHighlighted);
    }

    // 3. Hierarchy Edges (clean matte cubic Bézier traces + tiny arrowheads)
    for (const t of state.thoughts) {
      if (!t.parentId) continue;
      const parent = byId.get(t.parentId);
      if (!parent) continue;
      const alpha = Math.min(
        nodeVisibility(parent, viewport.zoom),
        nodeVisibility(t, viewport.zoom)
      );
      if (alpha <= 0.03) continue;
      const isHighlighted =
        state.selectedId === t.id ||
        state.selectedId === parent.id ||
        state.hoveredId === t.id;
      this._drawHierarchyEdge(ctx, viewport, parent, t, alpha, isHighlighted);
    }

    // 4. Live Reparent / Cross-Link preview line
    const activeSourceId = state.linkSourceId || state.reparentSourceId;
    if (activeSourceId && state.pointerScreen) {
      const src = byId.get(activeSourceId);
      if (src) {
        const p1 = viewport.worldToScreen(src.x, src.y);
        const p2 = state.pointerScreen;
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = LED_AMBER;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.stroke();
        ctx.restore();
      }
    }

    // 5. Tactile Hardware Cards (deeper first, active/selected last)
    const sorted = [...state.thoughts].sort((a, b) => {
      const aTop = a.id === activeFlippedId ? 2 : a.id === state.selectedId ? 1 : 0;
      const bTop = b.id === activeFlippedId ? 2 : b.id === state.selectedId ? 1 : 0;
      if (aTop !== bTop) return aTop - bTop;
      return b.depth - a.depth;
    });

    for (const t of sorted) {
      const alpha = nodeVisibility(t, viewport.zoom);
      if (alpha <= 0.03) continue;
      this._drawHardwareCard(
        ctx,
        viewport,
        t,
        alpha,
        state,
        rootIndexById.get(t.id) || null,
        hiddenChildrenById.get(t.id) || 0,
        childCountById.get(t.id) || 0
      );
    }

    ctx.restore();
  }

  _drawCalibrationDots(ctx, viewport) {
    // Minimalist matte dot matrix (quiet E-Ink ruler feel)
    const rawStep = 48 / viewport.zoom;
    const exp = Math.floor(Math.log2(Math.max(rawStep, 1e-4)));
    const step = Math.pow(2, exp);
    const screenStep = step * viewport.zoom;
    if (screenStep < 18) return;

    const topLeft = viewport.screenToWorld(0, 0);
    const bottomRight = viewport.screenToWorld(viewport.width, viewport.height);
    const startX = Math.floor(topLeft.x / step) * step;
    const startY = Math.floor(topLeft.y / step) * step;

    const dotAlpha = clamp((screenStep - 18) / 48, 0.14, 0.34);
    ctx.fillStyle = rgba(135, 140, 148, dotAlpha);

    for (let wx = startX; wx <= bottomRight.x; wx += step) {
      const sx = Math.round((wx - viewport.x) * viewport.zoom + viewport.width / 2);
      for (let wy = startY; wy <= bottomRight.y; wy += step) {
        const sy = Math.round((wy - viewport.y) * viewport.zoom + viewport.height / 2);
        ctx.fillRect(sx, sy, 1.4, 1.4);
      }
    }
  }

  _drawHierarchyEdge(ctx, viewport, parent, child, alpha, highlighted) {
    const c1 = viewport.worldToScreen(parent.x, parent.y);
    const c2 = viewport.worldToScreen(child.x, child.y);
    const dx = c2.x - c1.x;
    const dy = c2.y - c1.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 4) return;

    const ux = dx / dist;
    const uy = dy / dist;

    const d1 = getCardWorldDimensions(parent, this.getFlipProgress(parent.id));
    const d2 = getCardWorldDimensions(child, this.getFlipProgress(child.id));
    const r1 =
      rectBoundaryDistance((d1.w * viewport.zoom) / 2, (d1.h * viewport.zoom) / 2, ux, uy) +
      3;
    const r2 =
      rectBoundaryDistance((d2.w * viewport.zoom) / 2, (d2.h * viewport.zoom) / 2, -ux, -uy) +
      5;
    if (dist <= r1 + r2 + 2) return;

    const startX = c1.x + ux * r1;
    const startY = c1.y + uy * r1;
    const endX = c2.x - ux * r2;
    const endY = c2.y - uy * r2;

    const span = Math.hypot(endX - startX, endY - startY);
    const bend = Math.min(32, span * 0.13);
    const nx = -uy;
    const ny = ux;
    const cp1x = startX + (endX - startX) * 0.35 + nx * bend * 0.4;
    const cp1y = startY + (endY - startY) * 0.35 + ny * bend * 0.4;
    const cp2x = startX + (endX - startX) * 0.72 + nx * bend * 0.2;
    const cp2y = startY + (endY - startY) * 0.72 + ny * bend * 0.2;

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(startX, startY);
    ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, endX, endY);
    ctx.strokeStyle = highlighted
      ? rgba(230, 232, 235, 0.85 * alpha)
      : rgba(128, 134, 142, 0.45 * alpha);
    ctx.lineWidth = highlighted ? 1.4 : 1.1;
    ctx.stroke();

    // Crisp tiny arrowhead
    if (span >= 16) {
      const tx = endX - cp2x;
      const ty = endY - cp2y;
      const angle = Math.atan2(ty, tx);
      const headLen = clamp(span * 0.08, 4.5, 6.5);
      const spread = 0.42;

      ctx.beginPath();
      ctx.moveTo(endX, endY);
      ctx.lineTo(
        endX - headLen * Math.cos(angle - spread),
        endY - headLen * Math.sin(angle - spread)
      );
      ctx.moveTo(endX, endY);
      ctx.lineTo(
        endX - headLen * Math.cos(angle + spread),
        endY - headLen * Math.sin(angle + spread)
      );
      ctx.strokeStyle = highlighted
        ? rgba(230, 232, 235, 0.9 * alpha)
        : rgba(145, 150, 158, 0.6 * alpha);
      ctx.lineWidth = 1.1;
      ctx.stroke();
    }
    ctx.restore();
  }

  _drawCrossLink(ctx, viewport, a, b, alpha, highlighted) {
    const c1 = viewport.worldToScreen(a.x, a.y);
    const c2 = viewport.worldToScreen(b.x, b.y);
    const dx = c2.x - c1.x;
    const dy = c2.y - c1.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 4) return;

    const ux = dx / dist;
    const uy = dy / dist;
    const d1 = getCardWorldDimensions(a, this.getFlipProgress(a.id));
    const d2 = getCardWorldDimensions(b, this.getFlipProgress(b.id));
    const r1 =
      rectBoundaryDistance((d1.w * viewport.zoom) / 2, (d1.h * viewport.zoom) / 2, ux, uy) +
      3;
    const r2 =
      rectBoundaryDistance((d2.w * viewport.zoom) / 2, (d2.h * viewport.zoom) / 2, -ux, -uy) +
      3;
    if (dist <= r1 + r2) return;

    const sx = c1.x + ux * r1;
    const sy = c1.y + uy * r1;
    const ex = c2.x - ux * r2;
    const ey = c2.y - uy * r2;

    const nx = -uy;
    const ny = ux;
    const arc = Math.min(68, dist * 0.16);
    const cp1x = sx + (ex - sx) * 0.33 - nx * arc;
    const cp1y = sy + (ey - sy) * 0.33 - ny * arc;
    const cp2x = sx + (ex - sx) * 0.67 - nx * arc;
    const cp2y = sy + (ey - sy) * 0.67 - ny * arc;

    ctx.save();
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, ex, ey);
    ctx.strokeStyle = highlighted
      ? rgba(245, 158, 11, 0.88 * alpha)
      : rgba(135, 140, 148, 0.36 * alpha);
    ctx.lineWidth = highlighted ? 1.3 : 1.0;
    ctx.stroke();
    ctx.restore();
  }

  _drawHardwareCard(
    ctx,
    viewport,
    t,
    alpha,
    state,
    rootNum,
    hiddenChildren,
    totalChildren
  ) {
    const pos = viewport.worldToScreen(t.x, t.y);
    const flip = this.getFlipProgress(t.id);
    const dims = getCardWorldDimensions(t, flip);
    const sw = dims.w * viewport.zoom;
    const sh = dims.h * viewport.zoom;

    if (
      pos.x + sw < -60 ||
      pos.x - sw > viewport.width + 60 ||
      pos.y + sh < -60 ||
      pos.y - sh > viewport.height + 60
    ) {
      return;
    }

    const isSelected = state.selectedId === t.id;
    const isHovered = state.hoveredId === t.id;
    const isModeSource =
      state.linkSourceId === t.id || state.reparentSourceId === t.id;
    const isActive = isSelected || isModeSource || state.flippedId === t.id;

    const scaleX = Math.max(0.02, Math.abs(Math.cos(flip * Math.PI)));
    const showingBack = flip >= 0.5;
    const x = -sw / 2;
    const y = -sh / 2;
    const cornerR = clamp(Math.min(sw, sh) * 0.04, 2, 4);

    ctx.save();
    ctx.translate(pos.x, pos.y);
    ctx.scale(scaleX, 1);

    // Subtle recessed tray behind top-level hub modules (dark hardware inset)
    if (t.depth === 0 && !showingBack && sh >= 24) {
      const trayPad = 4;
      this._roundRect(ctx, x - trayPad, y - trayPad, sw + trayPad * 2, sh + trayPad * 2, cornerR + 1);
      ctx.fillStyle = rgba(29, 31, 33, 0.92 * alpha);
      ctx.fill();
      ctx.strokeStyle = rgba(66, 70, 76, 0.75 * alpha);
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    // Subtle stacked slate indicator if deeper children are hidden
    if (hiddenChildren > 0 && !showingBack && sh >= 18) {
      this._roundRect(ctx, x + 3, y + 3, sw, sh, cornerR);
      ctx.fillStyle = rgba(29, 31, 33, 0.95 * alpha);
      ctx.fill();
      ctx.strokeStyle = rgba(74, 79, 86, 0.8 * alpha);
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    // Matte dark card chassis (crisp, flat, tactile)
    this._roundRect(ctx, x, y, Math.max(4, sw), Math.max(3, sh), cornerR);
    ctx.fillStyle = isActive
      ? rgba(54, 58, 62, alpha)
      : rgba(47, 50, 53, alpha);
    ctx.fill();

    // Subtle top bevel highlight (machined dark aluminum / keycap edge)
    if (sh >= 20) {
      ctx.fillStyle = rgba(255, 255, 255, 0.06 * alpha);
      ctx.fillRect(x + 2, y + 1, Math.max(0, sw - 4), 1);
    }

    // Crisp hairline hardware border
    this._roundRect(ctx, x + 0.5, y + 0.5, Math.max(3, sw - 1), Math.max(2, sh - 1), cornerR);
    ctx.lineWidth = isActive ? 1.5 : 1.0;
    ctx.strokeStyle = isActive
      ? rgba(230, 232, 235, 0.85 * alpha)
      : isHovered
      ? rgba(160, 166, 174, 0.7 * alpha)
      : rgba(74, 79, 86, 0.95 * alpha);
    ctx.stroke();

    // Bottom-right tactile resize notch on selected front card
    if (isSelected && !showingBack && sh >= 22 && sw >= 42) {
      ctx.strokeStyle = LED_AMBER;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(x + sw - 9, y + sh - 3.5);
      ctx.lineTo(x + sw - 3.5, y + sh - 3.5);
      ctx.lineTo(x + sw - 3.5, y + sh - 9);
      ctx.stroke();
    }

    // Front card content
    const contentAlpha = clamp((sh - 16) / 14, 0, 1) * alpha;
    if (!showingBack && contentAlpha > 0.05 && state.editingId !== t.id) {
      const padX = clamp(sw * 0.08, 8, 14);
      const padY = clamp(sh * 0.14, 6, 12);
      const metaSize = clamp(sh * 0.135, 8, 10);
      const titleSize = clamp(sh * 0.21, 10, 15);
      const hasNote = Boolean(t.note && t.note.trim());
      const isFinished = t.status === "finished";
      const deadlineBadge = !isFinished ? formatDeadlineBadge(t.deadline) : null;

      // Top instrument strip: tiny 5px solid status LED + unit index + deadline/status readout
      if (sh >= 36) {
        const ledR = 2.6;
        const ledX = x + padX + ledR;
        const ledY = y + padY + metaSize * 0.5;
        ctx.beginPath();
        ctx.arc(ledX, ledY, ledR, 0, Math.PI * 2);
        ctx.fillStyle = isFinished
          ? LED_GREEN
          : deadlineBadge?.urgency === "red"
          ? LED_RED
          : isActive || deadlineBadge?.urgency === "amber"
          ? LED_AMBER
          : hasNote
          ? LED_GREEN
          : LED_OFF;
        ctx.fill();

        const prefix = t.depth === 0 && rootNum ? `UNIT ${rootNum}` : `L${t.depth}`;
        ctx.font = `500 ${metaSize}px ${MONO_FONT}`;
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillStyle = rgba(141, 146, 154, 0.92 * contentAlpha);
        ctx.fillText(prefix, ledX + 7, ledY);

        // Right-aligned quiet readout (DONE, deadline countdown, or nested count)
        let rightTag = "";
        let rightColor = rgba(141, 146, 154, 0.78 * contentAlpha);
        if (isFinished) {
          rightTag = "DONE";
          rightColor = rgba(34, 197, 94, 0.9 * contentAlpha);
        } else if (deadlineBadge) {
          rightTag = deadlineBadge.label;
          rightColor =
            deadlineBadge.urgency === "red"
              ? rgba(239, 68, 68, 0.95 * contentAlpha)
              : deadlineBadge.urgency === "amber"
              ? rgba(245, 158, 11, 0.95 * contentAlpha)
              : rgba(141, 146, 154, 0.85 * contentAlpha);
        } else if (hiddenChildren > 0 && totalChildren > 0) {
          rightTag = `+${hiddenChildren}`;
        } else if (totalChildren > 0) {
          rightTag = `${totalChildren} SUB`;
        }
        if (rightTag) {
          ctx.textAlign = "right";
          ctx.fillStyle = rightColor;
          ctx.fillText(rightTag, x + sw - padX, ledY);
        }

        // Subtle recessed divider rule
        const ruleY = Math.round(ledY + metaSize * 0.95) + 0.5;
        ctx.fillStyle = rgba(29, 31, 33, 0.85 * contentAlpha);
        ctx.fillRect(x + padX, ruleY, sw - padX * 2, 1);
      }

      // Main crisp off-white title (slightly muted when finished)
      ctx.font = `${t.depth === 0 ? 600 : 500} ${titleSize}px ${SANS_FONT}`;
      ctx.fillStyle = isFinished
        ? rgba(148, 154, 162, 0.78 * contentAlpha)
        : rgba(232, 234, 237, contentAlpha);
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";

      const lines = this._wrapText(ctx, t.title, sw - padX * 2, 2);
      const lineH = titleSize * 1.24;
      const centerY = sh >= 36 ? y + sh * 0.65 : 0;
      const startY = centerY - ((lines.length - 1) * lineH) / 2;

      lines.forEach((line, idx) => {
        ctx.fillText(line, x + padX, startY + idx * lineH);
      });
    }

    ctx.restore();
  }

  _wrapText(ctx, text, maxWidth, maxLines) {
    if (maxWidth <= 10) return [text.slice(0, 1)];
    const words = text.replace(/\s+/g, " ").trim().split(" ");
    const lines = [];
    let current = "";

    for (const word of words) {
      const candidate = current ? `${current} ${word}` : word;
      if (ctx.measureText(candidate).width <= maxWidth) {
        current = candidate;
      } else {
        if (current) {
          lines.push(current);
          if (lines.length === maxLines) {
            lines[maxLines - 1] = this._truncateLine(ctx, lines[maxLines - 1], maxWidth);
            return lines;
          }
          current = word;
        } else {
          lines.push(this._truncateLine(ctx, word, maxWidth));
          if (lines.length === maxLines) return lines;
          current = "";
        }
      }
    }
    if (current) {
      if (lines.length === maxLines - 1 && ctx.measureText(current).width > maxWidth) {
        lines.push(this._truncateLine(ctx, current, maxWidth));
      } else {
        lines.push(current);
      }
    }
    return lines.length ? lines : [""];
  }

  _truncateLine(ctx, text, maxWidth) {
    let out = text;
    while (out.length > 1 && ctx.measureText(out + "…").width > maxWidth) {
      out = out.slice(0, -1);
    }
    return out + "…";
  }

  _roundRect(ctx, x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.lineTo(x + w - rr, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + rr);
    ctx.lineTo(x + w, y + h - rr);
    ctx.quadraticCurveTo(x + w, y + h, x + w - rr, y + h);
    ctx.lineTo(x + rr, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - rr);
    ctx.lineTo(x, y + rr);
    ctx.quadraticCurveTo(x, y, x + rr, y);
    ctx.closePath();
  }
}
