# 智能分析化学

从化学测量学到自主科学系统的中文在线教材。站点采用 Docsify，结构参考 Happy-LLM 的章节式阅读体验，内容、视觉和代码均为本课程教材独立编写。

在线阅读：[智能分析化学](https://oaham725.github.io/intelligent-analytical-chemistry/)。

## 本地预览

```bash
python -m http.server 8000
```

访问 `http://localhost:8000`。

## 发布到 GitHub Pages

仓库已建立。将审阅后的修改提交并推送到`main`，现有Pages工作流会先运行交互测试，再部署网站；不必重复创建仓库。

## 检查与维护

```bash
node --test tests/textbook.test.cjs
```

需要Node.js 22或更新版本，无额外测试依赖。学生PR也会运行相同检查。正文、互动、参考来源和现有离线练习的关系见[全书互动使用与维护](docs/course/interactive-textbook.md)。自动检查不代替科学内容和引用的人工评阅。
