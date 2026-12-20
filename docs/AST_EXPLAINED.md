# ASTs from the beginning

A compiler or language implementation translates text into a representation it can process. One way to think about the early stages is to separate tokenization from parsing. A tokenizer recognizes pieces such as identifiers, keywords, punctuation and literals. A parser checks how those pieces fit the grammar and builds a syntax tree.

For the statement `total = price + fee`, tokens include the identifier `total`, the assignment sign, and an addition expression. A detailed syntax tree can keep grammar and punctuation. An **abstract syntax tree** (AST) keeps the program's meaning-bearing structure. Whitespace and most comments are absent, but a node can carry a source location.

```mermaid
graph TD
    M["Module"] --> A["Assign"]
    A --> T["Name total (Store)"]
    A --> B["BinOp +"]
    B --> P["Name price (Load)"]
    B --> F["Name fee (Load)"]
```

The `Assign` node is the parent of the target and value. The addition contains child nodes for its operands. The parent relationship is conveyed by fields such as `Assign.targets` and `Assign.value`. Python AST nodes have no general parent pointer. NEXUS passes scope information down during traversal.

## Try three standard-library tools

```python
import ast

tree = ast.parse("total = price + fee")
assignment = tree.body[0]
print(type(assignment).__name__, assignment.lineno)
print([node.id for node in ast.walk(tree) if isinstance(node, ast.Name)])
```

- `ast.parse()` returns a `Module` tree. It does not run the assignment.
- `tree.body[0]` selects the first statement.
- `ast.walk()` recursively enumerates descendant nodes. Treat its order as unspecified. NEXUS uses it to count nodes for the budget.

```python
class Names(ast.NodeVisitor):
    def visit_Assign(self, node):
        print("assignment on", node.lineno)
        self.generic_visit(node)

    def visit_Name(self, node):
        print(node.id)

Names().visit(tree)
```

`NodeVisitor` dispatches to methods named for each node type. Inside a custom method, `generic_visit(node)` visits its children. Remove that call from `visit_Assign` and the names inside the assignment are no longer visited by this visitor.

## How NEXUS traverses a scoped tree

NEXUS uses an explicit list stack in `SymbolExtractor.walk()`. This is a depth-first traversal (DFS): pop one node and add its children so the last child pushed is the next one processed.

```python
pending = [(tree, Scope())]
while pending:
    node, scope = pending.pop()
    # Handle the node and push children with their scopes.
```

The scope object tracks the current name and identifier. A class body uses a class scope. A nested function body receives the enclosing function's qualified name as a prefix. Definition headers and bodies use different contexts. For example, a decorator call belongs to the enclosing scope, while a call inside the function body belongs to that function.

```mermaid
flowchart TD
    Mod["Module scope"] --> H["Decorator tracked · module scope"]
    Mod --> C["Class Calculator"]
    C --> F["Calculator.subtotal"]
    F --> N["Calculator.subtotal.round_value"]
    F --> G["Generator expression scope"]
    G --> Call["self.valid(price)"]
```

Dry run for the [sample pricing module](../examples/analysis_sample/shop/pricing.py):

1. Enter `Calculator` and attach constructor and method definitions to its class scope.
2. Enter `subtotal` and create a callable symbol under `Calculator`.
3. Enter `round_value` and produce a separate nested-function symbol. Its body calls `value.quantize`.
4. Return to `subtotal` and visit `round_value(...)`, `sum(...)`, and the generator. Its `self.valid` call belongs to the generator scope.
5. Leave the file with names, locations and metrics. Source text and AST nodes are released.

Practice by running `python -m nexus analyze examples/analysis_sample --file shop/pricing.py --calls --top 30`. Compare the caller and callee fields with the syntax. Call records show what the code spells, while dispatch and rebinding require additional evidence.
