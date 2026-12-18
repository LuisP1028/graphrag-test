import { ALL_LEGEND_SWATCHES, EDGE_LEGEND_ITEMS, type SwatchShape } from "../lib/encoding";

function SwatchIcon({
  shape,
  fill,
  border,
  dashed,
}: {
  shape: SwatchShape;
  fill: string;
  border: string;
  dashed: boolean;
}) {
  const dash = dashed ? "3,2" : undefined;
  return (
    <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true" className="legend-svg">
      {shape === "diamond" ? (
        <polygon points="10,2 18,10 10,18 2,10" fill={fill} stroke={border} strokeWidth="1.6" />
      ) : shape === "hexagon" ? (
        <polygon
          points="10,2 17,6 17,14 10,18 3,14 3,6"
          fill={fill}
          stroke={border}
          strokeWidth="1.6"
        />
      ) : shape === "triangle" ? (
        <polygon points="10,2 18,17 2,17" fill={fill} stroke={border} strokeWidth="1.6" />
      ) : shape === "ellipse" ? (
        <circle cx="10" cy="10" r="7" fill={fill} stroke={border} strokeWidth="1.6" />
      ) : shape === "round-rectangle" ? (
        <rect
          x="3"
          y="4"
          width="14"
          height="12"
          rx="3"
          fill={fill}
          stroke={border}
          strokeWidth="1.6"
          strokeDasharray={dash}
        />
      ) : shape === "pentagon" ? (
        <polygon
          points="10,2 18,8 15,17 5,17 2,8"
          fill={fill}
          stroke={border}
          strokeWidth="1.6"
        />
      ) : shape === "octagon" ? (
        <polygon
          points="6,2 14,2 18,6 18,14 14,18 6,18 2,14 2,6"
          fill={fill}
          stroke={border}
          strokeWidth="1.6"
        />
      ) : shape === "star" ? (
        <polygon
          points="10,1.5 12.6,7 18.5,7.6 14,11.8 15.2,17.8 10,14.8 4.8,17.8 6,11.8 1.5,7.6 7.4,7"
          fill={fill}
          stroke={border}
          strokeWidth="1.4"
        />
      ) : (
        <rect x="3" y="4" width="14" height="12" fill={fill} stroke={border} strokeWidth="1.6" />
      )}
    </svg>
  );
}

export function Legend() {
  return (
    <div className="legend-stack">
      <div className="graph-legend" data-testid="graph-legend" aria-label="Graph encoding legend">
        {ALL_LEGEND_SWATCHES.map((spec) => (
          <div key={spec.key} className="legend-item" data-testid="legend-swatch">
            <SwatchIcon
              shape={spec.shape}
              fill={spec.fill}
              border={spec.border}
              dashed={spec.borderStyle === "dashed"}
            />
            <span>{spec.label}</span>
          </div>
        ))}
      </div>
      <div className="edge-legend" data-testid="edge-legend" aria-label="Edge relationship legend">
        {EDGE_LEGEND_ITEMS.map((edge) => {
          const dash =
            edge.lineStyle === "dashed" ? "4,2.5" : edge.lineStyle === "dotted" ? "1.6,2.2" : undefined;
          return (
            <div key={edge.edgeType} className="legend-item">
              <svg width="20" height="10" viewBox="0 0 20 10" aria-hidden="true">
                <line
                  x1="1"
                  y1="5"
                  x2="15"
                  y2="5"
                  stroke={edge.color}
                  strokeWidth="2"
                  strokeDasharray={dash}
                />
                <polygon points="15,2 19.5,5 15,8" fill={edge.color} />
              </svg>
              <span>{edge.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
