#include <stdio.h>
#include <string.h>
#include "markdown.h"

static int g_fails = 0;

#define CHECK(cond) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        g_fails++; \
    } \
} while (0)

int main(void)
{
    md_span_t spans[16];
    int n = markdown_parse("Hello **bold** and `code`", spans, 16);
    CHECK(n >= 3);
    int saw_bold = 0;
    int saw_code = 0;
    for (int i = 0; i < n; i++) {
        if (spans[i].style == MD_BOLD && strcmp(spans[i].text, "bold") == 0) {
            saw_bold = 1;
        }
        if (spans[i].style == MD_CODE && strcmp(spans[i].text, "code") == 0) {
            saw_code = 1;
        }
        CHECK(strchr(spans[i].text, '*') == NULL);
    }
    CHECK(saw_bold);
    CHECK(saw_code);

    n = markdown_parse("# Title\n- item", spans, 16);
    CHECK(n >= 2);
    CHECK(spans[0].style == MD_HEADING);
    CHECK(strcmp(spans[0].text, "Title") == 0);

    if (g_fails) {
        fprintf(stderr, "%d checks failed\n", g_fails);
        return 1;
    }
    printf("all markdown tests passed\n");
    return 0;
}
