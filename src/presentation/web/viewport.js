/** 2D infinite camera with smooth animated transitions and Mac trackpad gestures. */

export const MIN_ZOOM = 0.08;
export const MAX_ZOOM = 60.0;

export class Viewport {
  constructor() {
    this.x = 0; // world x at center of screen
    this.y = 0; // world y at center of screen
    this.zoom = 0.85;
    this.width = window.innerWidth;
    this.height = window.innerHeight;
    this._anim = null;
  }

  resize(width, height) {
    this.width = width;
    this.height = height;
  }

  worldToScreen(wx, wy) {
    return {
      x: (wx - this.x) * this.zoom + this.width / 2,
      y: (wy - this.y) * this.zoom + this.height / 2,
    };
  }

  screenToWorld(sx, sy) {
    return {
      x: (sx - this.width / 2) / this.zoom + this.x,
      y: (sy - this.height / 2) / this.zoom + this.y,
    };
  }

  panByScreenDelta(dx, dy) {
    this._anim = null;
    this.x -= dx / this.zoom;
    this.y -= dy / this.zoom;
  }

  zoomAtScreenPoint(sx, sy, factor) {
    this._anim = null;
    const before = this.screenToWorld(sx, sy);
    const nextZoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, this.zoom * factor));
    this.zoom = nextZoom;
    const after = this.screenToWorld(sx, sy);
    this.x += before.x - after.x;
    this.y += before.y - after.y;
  }

  flyTo(targetX, targetY, targetZoom, durationMs = 420) {
    const clampedZoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, targetZoom));
    this._anim = {
      startTime: performance.now(),
      duration: durationMs,
      fromX: this.x,
      fromY: this.y,
      fromLogZoom: Math.log(this.zoom),
      toX: targetX,
      toY: targetY,
      toLogZoom: Math.log(clampedZoom),
    };
  }

  fitThoughts(thoughts, padding = 140) {
    if (!thoughts.length) {
      this.flyTo(0, 0, 1.0);
      return;
    }
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const t of thoughts) {
      const r = t.radius || 40;
      minX = Math.min(minX, t.x - r);
      maxX = Math.max(maxX, t.x + r);
      minY = Math.min(minY, t.y - r);
      maxY = Math.max(maxY, t.y + r);
    }
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const spanX = Math.max(200, maxX - minX);
    const spanY = Math.max(200, maxY - minY);
    const availW = Math.max(200, this.width - padding * 2);
    const availH = Math.max(200, this.height - padding * 2);
    const targetZoom = Math.min(availW / spanX, availH / spanY, 1.35);
    this.flyTo(cx, cy, targetZoom, 480);
  }

  stepAnimation(now) {
    if (!this._anim) return false;
    const a = this._anim;
    const t = Math.min(1, (now - a.startTime) / a.duration);
    // Ease-out cubic
    const ease = 1 - Math.pow(1 - t, 3);
    this.x = a.fromX + (a.toX - a.fromX) * ease;
    this.y = a.fromY + (a.toY - a.fromY) * ease;
    this.zoom = Math.exp(a.fromLogZoom + (a.toLogZoom - a.fromLogZoom) * ease);
    if (t >= 1) {
      this._anim = null;
    }
    return true;
  }
}
