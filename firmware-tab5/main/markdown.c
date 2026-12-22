#include "markdown.h"

#include <stddef.h>
#include <string.h>

static void push_span(md_span_t *out, int max, int *n, md_style_t style, const char *start, size_t len)
{
    if (*n >= max || len == 0) {
        return;
    }
    if (len >= sizeof(out[*n].text)) {
        len = sizeof(out[*n].text) - 1;
    }
    memcpy(out[*n].text, start, len);
    out[*n].text[len] = '\0';
    out[*n].style = style;
    (*n)++;
}

int markdown_parse(const char *src, md_span_t *out, int max)
{
    int n = 0;
    if (src == NULL || out == NULL || max <= 0) {
        return 0;
    }

    const char *p = src;
    while (*p != '\0' && n < max) {
        md_style_t line_style = MD_TEXT;
        if (p == src || p[-1] == '\n') {
            if (*p == '#') {
                while (*p == '#' || *p == ' ') {
                    p++;
                }
                line_style = MD_HEADING;
            } else if ((p[0] == '-' || p[0] == '*') && p[1] == ' ') {
                p += 2;
            }
        }

        const char *start = p;
        md_style_t style = line_style;
        if (p[0] == '*' && p[1] == '*') {
            p += 2;
            start = p;
            while (*p != '\0' && !(p[0] == '*' && p[1] == '*')) {
                p++;
            }
            push_span(out, max, &n, MD_BOLD, start, (size_t)(p - start));
            if (p[0] == '*' && p[1] == '*') {
                p += 2;
            }
            continue;
        }
        if (*p == '`') {
            p++;
            start = p;
            while (*p != '\0' && *p != '`') {
                p++;
            }
            push_span(out, max, &n, MD_CODE, start, (size_t)(p - start));
            if (*p == '`') {
                p++;
            }
            continue;
        }

        while (*p != '\0' && *p != '\n' && *p != '`' && !(p[0] == '*' && p[1] == '*')) {
            p++;
        }
        push_span(out, max, &n, style, start, (size_t)(p - start));
        if (*p == '\n') {
            push_span(out, max, &n, MD_TEXT, "\n", 1);
            p++;
        }
    }
    return n;
}
