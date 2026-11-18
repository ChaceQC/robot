import matplotlib.pyplot as plt
import re

from plugins.ai_tools.rendering.block_renderers import MarkdownBlockRenderer
from plugins.ai_tools.rendering.font_config import configure_matplotlib_fonts, get_chinese_monospace_font
from plugins.ai_tools.rendering.styles import apply_render_style


configure_matplotlib_fonts()


class MarkdownRenderer:
    def __init__(self, figsize=(12, 8)):
        self.figsize = figsize
        self.fig, self.ax = plt.subplots(figsize=figsize)

        # 使用固定单位而不是相对单位
        self.unit_height = 0.03  # 基本单位高度
        self.margin = 0.5  # 边距（英寸）

        # 初始化坐标系统
        self.current_y = self.figsize[1] - self.margin  # 从顶部开始
        self.min_y = float('inf')  # 跟踪内容的最低y坐标

        # 设置固定间距（英寸）
        self.line_height = 0.3  # 行高
        self.paragraph_spacing = 0.15  # 段落间距
        self.header_spacing = 0.5  # 标题间距
        self.code_block_spacing = 0.2  # 代码块间距

        # 初始化坐标轴
        self.ax.set_xlim(0, self.figsize[0])
        self.ax.set_ylim(0, self.figsize[1])
        self.ax.axis('off')

        self.code_bg_color = '#D3D3D3'
        self.code_border_color = '#ddd'

        # 获取支持中文的等宽字体
        self.monospace_font = get_chinese_monospace_font()
        self.blocks = MarkdownBlockRenderer(self)

    def render_markdown(self, md_text, output_path, style='default'):
        """渲染Markdown文本为图片"""

        # 设置样式
        apply_render_style(self, style)

        # 分割文本行
        lines = md_text.strip().split('\n')
        i = 0

        while i < len(lines):
            line = lines[i].strip()

            if not line:  # 空行
                self.current_y -= self.line_height
                i += 1
                continue

            # 检查水平线
            if re.match(r'^---+\s*$', line):
                self.blocks.render_horizontal_line()
                i += 1
                continue

            # 检查标题
            header_match = re.match(r'^(#{1,6})\s+(.+)$', line)
            if header_match:
                level = len(header_match.group(1))
                text = header_match.group(2)
                self.blocks.render_header(text, level)
                i += 1
                continue

            # 检查代码块
            if line.startswith('```'):
                code_lines = []
                i += 1
                while i < len(lines) and not lines[i].strip().startswith('```'):
                    code_lines.append(lines[i])
                    i += 1
                self.blocks.render_code_block('\n'.join(code_lines))
                i += 1
                continue

            # 检查列表
            if re.match(r'^\s*[\-\*\+]\s+', line):
                list_lines = []
                start_i = i

                # 收集连续的列表项
                while i < len(lines):
                    current_line = lines[i]
                    stripped_line = current_line.lstrip()

                    if not stripped_line:  # 空行
                        list_lines.append(current_line)
                        i += 1
                        continue

                    # 检查是否为列表项
                    if re.match(r'^\s*[\-\*\+]\s+', stripped_line):
                        list_lines.append(current_line)
                        i += 1
                    else:
                        break

                if list_lines:
                    self.blocks.render_list(list_lines)
                continue

            # 普通段落 - 现在处理包含链接和图片的段落
            self.blocks.render_paragraph(line)
            i += 1

        # 动态调整画布大小以适应内容
        self.adjust_canvas()

        plt.savefig(output_path, dpi=150, bbox_inches='tight',
                    facecolor=self.bg_color, edgecolor='none')
        plt.close()
        print(f"Markdown 已渲染为图片: {output_path}")

    def adjust_canvas(self):
        """动态调整画布大小以适应内容"""
        # 计算内容所需的最小高度
        content_height = self.figsize[1] - self.min_y + self.margin

        # 如果内容高度超过当前画布，调整画布大小
        if content_height > self.figsize[1]:
            # 计算新的高度（保持宽度不变）
            new_height = content_height
            self.fig.set_size_inches(self.figsize[0], new_height)

            # 调整y轴限制
            self.ax.set_ylim(self.min_y - self.margin, self.figsize[1])

    def update_min_y(self, y=None):
        """更新内容的最低y坐标"""
        if y is None:
            y = self.current_y
        self.min_y = min(self.min_y, y)


def markdown_to_image(md_text, output_path, style='default', figsize=(12, 8)):
    """
    将 Markdown 文本渲染为图片

    参数:
        md_text: Markdown 格式的文本
        output_path: 输出图片的路径
        style: 样式主题 ('default', 'dark', 'github')
        figsize: 图片尺寸，默认为(12, 8)
    """
    renderer = MarkdownRenderer(figsize=figsize)
    renderer.render_markdown(md_text, output_path, style)

if __name__ == '__main__':
    md_text = \
r"""
# Markdown 渲染测试

## 代码块测试


下面是一个C++代码示例：

```cpp
#include <iostream>
#include <vector>

using namespace std;

int main() {
    vector<int> numbers = {1, 2, 3, 4, 5};

    for (int num : numbers) {
        cout << "Number: " << num << endl;
    }

    return 0;
}
```

# 标题1
## 标题2
### 标题3
#### 标题4
##### 标题5
###### 标题6

普通文本

列表:
- 项目1
- 项目2
- 项目3
    - 项目3.1

---

链接: 

[百度](https://www.baidu.com)

网络图片: 

![图片](https://gips3.baidu.com/it/u=1821127123,1149655687&fm=3028&app=3028&f=JPEG&fmt=auto?w=720&h=1280)

本地图片： ![图片](D:\PythonProject\robot\4D0FF0EC82F3EA9334BDC6B833D45B5C.jpg) 啊。

```cpp
#include <bits/stdc++.h>

int main()
{
    return 0;
    return 0;
    return 0;
    return 0;
    return 0;
}
```

```cpp
#include <iostream>
#include <vector>

using namespace std;

int main() {
    vector<int> numbers = {1, 2, 3, 4, 5};

    for (int num : numbers) {
        cout << "Number: " << num << endl;
    }

    return 0;
}
```

#### 粗体文本 和 斜体文本 以及 行内代码 的测试。

**粗体文本** 和 *斜体文本* 以及 `行内代码` 的测试。

**English** 和 *English* 

#### Latex测试

字母 $a = 3^{10}$ 。

1. 2
2. 5

"""

    markdown_to_image(md_text, 'output.png', 'github')
