"""
ECharts Configuration Examples for Each Chart Type
These are used as reference for the DataFormatter to generate proper configurations.
"""

barGraphInstruction = '''
ECharts Bar Chart Configuration:

{
  "xAxis": {
    "type": "category",
    "data": ["Jan", "Feb", "Mar", "Apr", "May", "Jun"],
    "name": "Month"
  },
  "yAxis": {
    "type": "value",
    "name": "Income"
  },
  "series": [
    {
      "name": "Income",
      "type": "bar",
      "data": [21.5, 25.0, 47.5, 64.8, 105.5, 133.2]
    }
  ],
  "tooltip": {
    "trigger": "axis"
  }
}

// Multi-series example:
{
  "xAxis": {
    "type": "category",
    "data": ["Series A", "Series B", "Series C"]
  },
  "yAxis": {
    "type": "value"
  },
  "series": [
    { "name": "American", "type": "bar", "data": [10, 15, 20] },
    { "name": "European", "type": "bar", "data": [20, 25, 30] }
  ],
  "legend": {
    "data": ["American", "European"]
  },
  "tooltip": {
    "trigger": "axis"
  }
}
'''

horizontalBarGraphInstruction = '''
ECharts Horizontal Bar Chart Configuration:

{
  "xAxis": {
    "type": "value",
    "name": "Value"
  },
  "yAxis": {
    "type": "category",
    "data": ["Jan", "Feb", "Mar", "Apr", "May", "Jun"],
    "name": "Month"
  },
  "series": [
    {
      "name": "Income",
      "type": "bar",
      "data": [21.5, 25.0, 47.5, 64.8, 105.5, 133.2]
    }
  ],
  "tooltip": {
    "trigger": "axis"
  }
}
'''

lineGraphInstruction = '''
ECharts Line Chart Configuration:

{
  "xAxis": {
    "type": "category",
    "data": ["2025-09-01", "2025-09-02", "2025-09-03", "2025-09-04", "2025-09-05"],
    "name": "Date"
  },
  "yAxis": {
    "type": "value",
    "name": "Value"
  },
  "series": [
    {
      "name": "Average",
      "type": "line",
      "data": [7.07, 7.08, 7.07, 7.04, 7.01],
      "smooth": true
    },
    {
      "name": "Minimum",
      "type": "line",
      "data": [6.56, 6.93, 6.90, 6.89, 6.56],
      "smooth": true
    }
  ],
  "legend": {
    "data": ["Average", "Minimum"]
  },
  "tooltip": {
    "trigger": "axis"
  }
}
'''

pieChartInstruction = '''
ECharts Pie Chart Configuration:

{
  "series": [
    {
      "name": "Category",
      "type": "pie",
      "radius": ["40%", "70%"],
      "data": [
        { "name": "Category A", "value": 335 },
        { "name": "Category B", "value": 310 },
        { "name": "Category C", "value": 234 },
        { "name": "Category D", "value": 135 },
        { "name": "Category E", "value": 1548 }
      ],
      "emphasis": {
        "itemStyle": {
          "shadowBlur": 10,
          "shadowOffsetX": 0,
          "shadowColor": "rgba(0, 0, 0, 0.5)"
        }
      }
    }
  ],
  "legend": {
    "orient": "vertical",
    "left": "left",
    "data": ["Category A", "Category B", "Category C", "Category D", "Category E"]
  },
  "tooltip": {
    "trigger": "item",
    "formatter": "{a} <br/>{b}: {c} ({d}%)"
  }
}
'''

scatterPlotInstruction = '''
ECharts Scatter Plot Configuration:

{
  "xAxis": {
    "type": "value",
    "name": "X"
  },
  "yAxis": {
    "type": "value",
    "name": "Y"
  },
  "series": [
    {
      "name": "Data Points",
      "type": "scatter",
      "data": [
        [10, 20],
        [15, 25],
        [20, 30],
        [25, 35],
        [30, 40]
      ],
      "symbolSize": 10
    }
  ],
  "tooltip": {
    "trigger": "item"
  }
}

// Multi-series example:
{
  "xAxis": {
    "type": "value",
    "name": "Height"
  },
  "yAxis": {
    "type": "value",
    "name": "Weight"
  },
  "series": [
    {
      "name": "Male",
      "type": "scatter",
      "data": [[170, 70], [175, 75], [180, 80], [185, 85]],
      "symbolSize": 10
    },
    {
      "name": "Female",
      "type": "scatter",
      "data": [[155, 50], [160, 55], [165, 60], [170, 65]],
      "symbolSize": 10
    }
  ],
  "legend": {
    "data": ["Male", "Female"]
  },
  "tooltip": {
    "trigger": "item"
  }
}
'''

graph_instructions = {
    "bar": barGraphInstruction,
    "horizontal_bar": horizontalBarGraphInstruction,
    "line": lineGraphInstruction,
    "pie": pieChartInstruction,
    "scatter": scatterPlotInstruction
}
