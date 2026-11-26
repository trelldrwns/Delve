-- Pandoc filter for the submission report: page breaks, contents, figure/table numbering,
-- drops Mermaid sources (rendered to PNG separately) and image sections whose files are missing.
local docx = FORMAT:match("docx") ~= nil
local fig_n, tab_n = 0, 0

local function exists(path)
  local f = io.open(path, "rb")
  if f then f:close() return true end
  return false
end

local function all_images_exist(blocks)
  local ok = true
  pandoc.Div(blocks):walk({ Image = function(img) if not exists(img.src) then ok = false end end })
  return ok
end

local function toc_html(blocks)
  local items = { pandoc.Para({ pandoc.Strong("Contents") }) }
  for _, b in ipairs(blocks) do
    if b.t == "Header" and b.level <= 2 then
      local cls = b.level == 1 and "toc1" or "toc2"
      table.insert(items, pandoc.Div({ pandoc.Plain({ pandoc.Link(b.content, "#" .. b.identifier) }) },
        pandoc.Attr("", { cls })))
    end
  end
  return pandoc.Div(items, pandoc.Attr("", { "contents" }))
end

local TOC_XML = [[
<w:p><w:pPr><w:pStyle w:val="TOCHeading"/></w:pPr><w:r><w:t>Contents</w:t></w:r></w:p>
<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \o "1-2" \h \z \u </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>Right-click here and choose Update Field to build the contents.</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>]]

function Pandoc(doc)
  local kept = {}
  for _, b in ipairs(doc.blocks) do
    if b.t == "Div" and b.classes:includes("needs-images") then
      if all_images_exist(b.content) then
        for _, x in ipairs(b.content) do table.insert(kept, x) end
      end
    elseif not (b.t == "CodeBlock" and b.classes:includes("mermaid")) then
      table.insert(kept, b)
    end
  end
  local out = {}
  for i, b in ipairs(kept) do
    local next_h1 = kept[i + 1] and kept[i + 1].t == "Header" and kept[i + 1].level == 1
    if b.t == "Div" and b.classes:includes("pagebreak") and docx and next_h1 then
      -- Heading 1 already breaks the page in the DOCX style
    elseif b.t == "Div" and b.classes:includes("pagebreak") then
      table.insert(out, docx and pandoc.RawBlock("openxml", '<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        or pandoc.RawBlock("html", '<div class="pagebreak"></div>'))
    elseif b.t == "Div" and b.classes:includes("toc") then
      table.insert(out, docx and pandoc.RawBlock("openxml", TOC_XML) or toc_html(kept))
    else
      table.insert(out, b)
    end
  end
  doc.blocks = out
  return doc:walk({
    Figure = function(f)
      fig_n = fig_n + 1
      local cap = pandoc.utils.blocks_to_inlines(f.caption.long)
      table.insert(cap, 1, pandoc.Str("Figure " .. fig_n .. ": "))
      f.caption.long = { pandoc.Plain(cap) }
      return f
    end,
    Table = function(t)
      tab_n = tab_n + 1
      local cap = pandoc.utils.blocks_to_inlines(t.caption.long)
      table.insert(cap, 1, pandoc.Str("Table " .. tab_n .. ": "))
      t.caption.long = { pandoc.Plain(cap) }
      return t
    end,
  })
end
