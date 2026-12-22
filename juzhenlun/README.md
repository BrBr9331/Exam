# 矩阵论 · 考前高分笔记

《矩阵论》课程复习讲义。内容依据课程课件、谢冬秀《矩阵理论及方法》与历年试题整理，**面向考试**：每章包含考点地图、知识讲解、手算流程、真题风格例题、易错点和练习题；练习题解答单独成文，便于先做后对。

> 说明：本讲义为个人复习资料，非官方讲义；例题数字均经过核对，练习题请先独立完成。

**符号约定**：

| 记号 | 含义 |
|---|---|
| $\mathbb R,\mathbb C$ | 实数域、复数域 |
| $A^T,A^H$ | 转置、共轭转置 |
| $R(A),N(A)$ | 列空间（值域/像，range）、零空间（核，null space）： $R(A)=\lbrace Ax\rbrace$ 为全体像， $N(A)=\lbrace x:Ax=0\rbrace$ 为 $Ax=0$ 的解集 |
| $R(A^H),N(A^H)$ | 行空间（row space）、左零空间（left null space） |
| $\mathrm{rank}(A)$ | 秩（rank） |
| $\rho(A)$ | 谱半径（特征值模的最大值） |
| $\sigma_i$ | 奇异值 |
| $A^+$ | Moore–Penrose 加号逆 |
| $J_m(\lambda)$ | 以 $\lambda$ 为对角元的 $m$ 阶 Jordan 块 |

> 记号： $R$ = range（值域），不是 row；行空间写作 $R(A^T)$ 或 $R(A^H)$。

**常用运算记号**：

| 记号 | 含义 |
|---|---|
| $\dim V$ | 线性空间的维数（dimension）：一组基中向量的个数 |
| $B^k$ | 矩阵幂： $k$ 个 $B$ 相乘，约定 $B^0=I$ |
| $\mathrm{diag}(d_1,\dots,d_n)$ | 对角矩阵（diagonal matrix）：以 $d_1,\dots,d_n$ 为对角元 |
| $\mathrm{diag}(A_1,\dots,A_s)$ | 分块对角矩阵：以 $A_1,\dots,A_s$ 为对角块 |
| $\mathrm{tr}(A)$ | 迹（trace）：主对角线元素之和 |
| $\det(A)$ | 行列式（determinant） |
| $\mathrm{span}\lbrace \alpha_1,\dots,\alpha_s\rbrace$ | 张成（span）：由 $\alpha_1,\dots,\alpha_s$ 生成的最小子空间 |
| $\mathrm{Im}\thinspace T,\ker T$ | 像（image）、核（kernel）：线性变换 $T$ 的值域与零空间 |
| $\mathrm{cond}_p(A)$ | $p$-条件数（condition number） |
| $\mathrm{sgn}(x)$ | 符号函数（sign） |
| $\mathrm{Re}\thinspace\lambda$ | 实部（real part）：复数 $\lambda$ 的实部 |
| $\mathrm{vec}(A)$ | 按列拉直（vectorization）：把矩阵按列拼成的长向量 |
| $\lVert x\rVert_p$ | 向量的 $p$-范数 |
| $\oplus$ | 直和 |
| $\otimes$ | 克罗内克积（Kronecker product） |
| $\perp$ | 正交补 |
| $\sim$ | 相似 |
| $\mid$ | 多项式整除 |
| $E_{ij}$ | 矩阵单位（第 $i$ 行第 $j$ 列为 1，其余为 0） |
| $e_i$ | 第 $i$ 个标准单位向量 |

> 对 $n$ 阶矩阵 $B$： $N(B)$ 的维数等于 $Bx=0$ 的基础解系所含向量个数，故 $\dim N(B)=n-\mathrm{rank}(B)$；而 $\dim R(B)=\mathrm{rank}(B)$。

---

## 文件索引

| 章 | 文件 | 主要内容 | 真题权重 | 练习题解答 |
|---|---|---|---|---|
| 1 | [第1章-线性空间与线性变换](第1章-线性空间与线性变换.md) | 基与坐标、过渡矩阵、子空间、值域与核、内积与最佳逼近 | ★★★★ | [解答](第1章-练习题解答.md) |
| 2 | [第2章-矩阵分解](第2章-矩阵分解.md) | Givens/Householder、Jordan、舒尔（Schur）、QR、满秩分解、SVD | ★★★★★ | [解答](第2章-练习题解答.md) |
| 3 | [第3章-矩阵范数及其应用](第3章-矩阵范数及其应用.md) | 向量/矩阵范数、谱半径、收敛性、条件数 | ★★★★ | [解答](第3章-练习题解答.md) |
| 4 | [第4章-矩阵分析](第4章-矩阵分析.md) | 矩阵级数、矩阵函数、矩阵微积分、 $e^{At}$ 解微分方程 | ★★★★ | [解答](第4章-练习题解答.md) |
| 5 | [第5章-特征值的估计](第5章-特征值的估计.md) | 可约矩阵、对角占优、Gerschgorin 圆盘、Rayleigh 商 | ★★★★ | [解答](第5章-练习题解答.md) |
| 6 | [第6章-广义逆矩阵](第6章-广义逆矩阵.md) | Penrose 方程、五类广义逆、 $A^+$、最小范数/最小二乘解 | ★★★★ | [解答](第6章-练习题解答.md) |

---

## 一、考试结构（依据历年真题归纳）

各年题型与分值略有变化，常见结构如下：

| 题型 | 分值 | 题量 | 主要来源 |
|---|---|---|---|
| 填空题 | 15–20 分 | 5 题 | 过渡矩阵、范数、Jordan、收敛性、维数 |
| 计算题 | 70 分 | 7 题 × 10 分 | 子空间、值域核、Jordan、QR、SVD、满秩分解+广义逆、Gerschgorin |
| 证明题 | 10–15 分 | 1–2 题 | 直和、范数相容、正定性、Gerschgorin 实特征值 |
| 应用题 | 10 分 | 1 题 | $\dot x=Ax$ 的解 |
| 论述题 | 20 分 | 1 题 | “谈谈你对矩阵相似的理解”（部分年份） |

考试时间 **120 分钟**。

### 高频题型清单（按“必拿分”排序）

1. **Gerschgorin 圆盘分离特征值**（10 分）：写圆盘 → 相似变换 $DAD^{-1}$ → 判断孤立 → 实矩阵共轭成对。
2. **满秩分解 + $A^+$ + 解方程**（10 分）：行最简形取 $F,G$ → 套 $A^+$ 公式 → 判相容 → 写极小范数解/最小二乘解。
3. **Jordan 标准形**（10 分）： $\lambda I-A$ → 行列式因子 → 不变因子 → 初等因子 → 写块。
4. **QR 分解**（10 分）：格拉姆–施密特正交化或 Householder。
5. **SVD**（10 分）： $A^HA$ 特征值 → 奇异值 → $v_i$ → $u_i=Av_i/\sigma_i$ → 补全 $U$。
6. **子空间交 / 值域与核**（10 分）：设待定系数解方程组 / 行化简。
7. **$\dot x=Ax$**（10 分）：求 $e^{At}$，代初值。
8. **范数相容性证明**（10 分）：柯西–施瓦茨不等式两次放缩。
9. **$N(A)\oplus R(A^H)$**（10 分）：交集为零 + 维数相加。
10. **最佳逼近**（10 分）：解格拉姆方程。

---

## 二、各章分值地图

> 同一道题常跨章，故分值有重叠，仅用于安排复习优先级。

| 章 | 可能分值 | 说明 |
|---|---|---|
| 1 线性空间与线性变换 | 20–25 | 1 填空 + 1 计算 + 可能 1 证明（直和） |
| 2 矩阵分解 | 40–50 | Jordan、QR、SVD、满秩分解各 10 分，可能再加论述 20 分 |
| 3 矩阵范数 | 15–20 | 1 填空 + 条件数 + 可能 1 证明（范数不等式） |
| 4 矩阵分析 | 15–20 | 1 填空 + 1 应用题 |
| 5 特征值估计 | 20 | 1 计算 + 可能 1 证明（Gerschgorin 实特征值） |
| 6 广义逆 | 10–15 | 与满秩分解合并考一道 10 分题 |

---

## 三、三轮复习路线

### 第一轮：搭骨架（计算题）

按 **第 1 章 → 第 2 章 → 第 6 章** 顺序：

1. 第 1 章：背熟过渡矩阵、坐标变换、值域/核求法；
2. 第 2 章：把 Jordan、QR、满秩分解、SVD 各手算 2 遍，形成固定流程；
3. 第 6 章：记住五类广义逆的 Penrose 编号，练“满秩分解 → $A^+$ → 判相容 → 写解”的完整链条。

目标：拿到计算题的 **60–70 分**。

### 第二轮：补填空与证明

按 **第 3 章 → 第 4 章 → 第 5 章** 顺序：

1. 第 3 章：背 $\lVert A\rVert_1,\lVert A\rVert_\infty,\lVert A\rVert_2,\lVert A\rVert_F$ 公式，记 $\rho(A)\lt 1$ 判据；
2. 第 4 章：记 $e^{At}$ 的三种算法与常数变易公式；
3. 第 5 章：把 Gerschgorin 答题模板背到能默写。

目标：填空 + 证明再拿 **25–35 分**。

### 第三轮：套卷模拟

- 限时完成一套真题，按“填空 → 计算 → 证明 → 应用”顺序；
- 对答案只标“错因”：公式记错、方向弄反、计算失误、概念不清；
- 错题回到对应章节的“易错点清单”，第二天重做一遍；
- 考前最后一遍只看每章的“考点地图 + 易错点 + 公式速查”。

---

## 四、考场策略

1. **先扫全卷**：把“满秩分解 + 广义逆”“Gerschgorin”“Jordan”这三道最有把握的题标记出来，优先做。
2. **填空不恋战**：不会的先跳过，最后用特殊值/量纲/范数不等式猜。
3. **计算题写清步骤**：即使结果算错，公式、行列式因子、圆盘、分解形式都有步骤分。
4. **证明题先写“要证什么”**：直和题写“交集为零 + 维数和为 $n$”；范数题写“要证 $\lVert Ax\rVert\le\lVert A\rVert\lVert x\rVert$”。
5. **论述题分点作答**：定义、几何意义、不变量、完全不变量、可对角化判据、应用、与其他等价关系比较——每点都是分。
6. **留时间检查**：用 $\lVert A\rVert_2\le\lVert A\rVert_F$、 $QR=A$、 $A=FG$、 $A=U\Sigma V^H$ 回代验算。

---

## 五、公式速查

### 第 1 章

$$
(\beta)=(\alpha)C,\qquad x_\alpha=Cx_\beta,\qquad B=C^{-1}AC.
$$

$$
\dim(W_1+W_2)=\dim W_1+\dim W_2-\dim(W_1\cap W_2).
$$

$$
\dim\ker T+\dim\mathrm{Im}\thinspace T=n.
$$

$$
\mathbb C^n=N(A)\oplus R(A^H).
$$

### 第 2 章

$$
d_k=\frac{D_k}{D_{k-1}},\qquad (\lambda-\lambda_0)^m\longleftrightarrow J_m(\lambda_0).
$$

$$
A=QR,\qquad A=FG,\qquad A=U\Sigma V^H.
$$

$$
A^+=G^H(GG^H)^{-1}(F^HF)^{-1}F^H.
$$

### 第 3 章

$$
\lVert A\rVert_1=\max_j\sum_i|a_{ij}|,\qquad
\lVert A\rVert_\infty=\max_i\sum_j|a_{ij}|,\qquad
\lVert A\rVert_2=\sigma_{\max}(A).
$$

$$
\rho(A)\le\lVert A\rVert,\qquad
\sum_{k=0}^\infty A^k=(I-A)^{-1}\ (\rho(A)\lt 1).
$$

$$
\mathrm{cond}_2(A)=\frac{\sigma_1}{\sigma_n}.
$$

### 第 4 章

$$
e^{At}=\sum_{k=0}^\infty\frac{A^kt^k}{k!},\qquad
\frac{d}{dt}e^{At}=Ae^{At}.
$$

$$
e^{tJ_m(\lambda)}=e^{\lambda t}
\begin{pmatrix}
1&t&\frac{t^2}{2!}&\cdots\cr
0&1&t&\cdots\cr
&&\ddots&\cr
&&&1
\end{pmatrix}.
$$

$$
x(t)=e^{At}x_0+\int_0^te^{A(t-s)}f(s)\thinspace ds.
$$

### 第 5 章

$$
G_i=\lbrace z:|z-a_{ii}|\le R_i\rbrace,\qquad R_i=\sum_{j\ne i}|a_{ij}|.
$$

$$
B=DAD^{-1}:\quad R_i'=d_i\sum_{j\ne i}\frac{|a_{ij}|}{d_j}.
$$

$$
\lambda_{\min}\le\frac{x^HAx}{x^Hx}\le\lambda_{\max}\quad(A=A^H).
$$

### 第 6 章

$$
AXA=A,\quad XAX=X,\quad (AX)^H=AX,\quad (XA)^H=XA.
$$

$$
A^+=(A^HA)^{-1}A^H\ (\text{列满秩}),\qquad
A^+=A^H(AA^H)^{-1}\ (\text{行满秩}).
$$

$$
x=A^+b=\text{极小范数最小二乘解}.
$$

---

## 六、内容范围说明

本讲义覆盖第 1–6 章。其中 2.4 节与第 6 章依据教材和历年试题补全，其余章节依据课程课件整理；公式与记号已按本课程约定统一。

---

## 七、使用建议

- 每章先读“0. 考点地图”，知道什么必须会；
- 例题遮住解答自己写一遍，再对照；
- 先限时完成练习题，再打开同章的“练习题解答”对照，只标错因（公式记错、方向弄反、概念不清）；
- 练习题以填空、计算为主；证明题按历年频率只在第 1、3、5 章各保留 1 道，时间紧可先跳过；
- 考前只看“易错点清单 + 公式速查”，不要重新啃全书。

---

## 八、写作与渲染

本目录全部为 Markdown，直接推 GitHub 阅读。GitHub 的解析器比本地预览严格，
公式写法有硬约束（`$$` 必须独立成块、`$` 两侧留空格、行内不能用 `\begin{}` 等）。
生成或修改任何一章之前，先读仓库根的 [`AGENTS.md`](../AGENTS.md)（通用渲染与写作规则）和本目录的 [`AGENTS.md`](./AGENTS.md)（矩阵论讲义的内容规范），改完在仓库根执行
`python _tools/github_math_check.py "juzhenlun/*.md"` 自检。

