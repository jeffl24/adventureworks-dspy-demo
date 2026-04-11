import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import { Box, Paper, Typography, useTheme } from '@mui/material';
import { EChartsOption } from 'echarts';

interface ChartDisplayProps {
  chartData: EChartsOption;
  visualizationType?: string;
  title?: string;
}

/**
 * ChartDisplay - Renders ECharts visualizations from the charting agent.
 *
 * The charting agent produces ECharts-compatible configuration objects
 * which this component renders using echarts-for-react.
 */
const ChartDisplay: React.FC<ChartDisplayProps> = ({
  chartData,
  visualizationType,
  title
}) => {
  const theme = useTheme();

  // Merge chart data with default styling options
  const chartOptions = useMemo((): EChartsOption => {
    if (!chartData) return {};

    // Base options with dark/light theme support
    const baseOptions: EChartsOption = {
      backgroundColor: 'transparent',
      textStyle: {
        color: theme.palette.text.primary,
      },
      title: title ? {
        text: title,
        left: 'center',
        textStyle: {
          color: theme.palette.text.primary,
          fontSize: 16,
          fontWeight: 500,
        }
      } : undefined,
      grid: {
        left: '3%',
        right: '4%',
        bottom: '10%',
        top: title ? '15%' : '10%',
        containLabel: true
      },
      // Color palette that works well in both light and dark modes
      color: [
        '#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de',
        '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc', '#48b8d0'
      ],
    };

    // Merge with incoming chart data
    const mergedOptions: EChartsOption = {
      ...baseOptions,
      ...chartData,
    };

    // Style xAxis if present
    if (mergedOptions.xAxis) {
      const xAxis = Array.isArray(mergedOptions.xAxis)
        ? mergedOptions.xAxis
        : [mergedOptions.xAxis];

      mergedOptions.xAxis = xAxis.map(axis => ({
        ...axis,
        axisLine: {
          lineStyle: {
            color: theme.palette.divider,
          }
        },
        axisLabel: {
          color: theme.palette.text.secondary,
          rotate: (axis as any).data?.length > 10 ? 45 : 0,
        },
        nameTextStyle: {
          color: theme.palette.text.secondary,
        }
      }));
    }

    // Style yAxis if present
    if (mergedOptions.yAxis) {
      const yAxis = Array.isArray(mergedOptions.yAxis)
        ? mergedOptions.yAxis
        : [mergedOptions.yAxis];

      mergedOptions.yAxis = yAxis.map(axis => ({
        ...axis,
        axisLine: {
          lineStyle: {
            color: theme.palette.divider,
          }
        },
        axisLabel: {
          color: theme.palette.text.secondary,
        },
        nameTextStyle: {
          color: theme.palette.text.secondary,
        },
        splitLine: {
          lineStyle: {
            color: theme.palette.divider,
            type: 'dashed',
          }
        }
      }));
    }

    // Style legend if present
    if (mergedOptions.legend) {
      mergedOptions.legend = {
        ...(typeof mergedOptions.legend === 'object' ? mergedOptions.legend : {}),
        textStyle: {
          color: theme.palette.text.secondary,
        }
      };
    }

    // Enhanced tooltip
    if (mergedOptions.tooltip) {
      mergedOptions.tooltip = {
        ...(typeof mergedOptions.tooltip === 'object' ? mergedOptions.tooltip : {}),
        backgroundColor: theme.palette.background.paper,
        borderColor: theme.palette.divider,
        textStyle: {
          color: theme.palette.text.primary,
        }
      };
    }

    return mergedOptions;
  }, [chartData, theme, title]);

  if (!chartData) {
    return null;
  }

  return (
    <Paper
      elevation={1}
      sx={{
        p: 2,
        my: 2,
        borderRadius: 2,
        backgroundColor: theme.palette.background.paper,
        border: `1px solid ${theme.palette.divider}`,
      }}
    >
      {visualizationType && (
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{
            display: 'block',
            mb: 1,
            textTransform: 'uppercase',
            letterSpacing: '0.5px',
            fontWeight: 500,
          }}
        >
          {visualizationType.replace('_', ' ')} Chart
        </Typography>
      )}
      <Box sx={{ width: '100%', minHeight: 350 }}>
        <ReactECharts
          option={chartOptions}
          style={{ height: '350px', width: '100%' }}
          notMerge={true}
          lazyUpdate={true}
          opts={{ renderer: 'svg' }}
        />
      </Box>
    </Paper>
  );
};

export default ChartDisplay;
