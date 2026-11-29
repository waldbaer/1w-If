#!/usr/bin/env bash
# Regenerates the hardware documentation exports in hardware/doc/ from the KiCad project:
#   1w-If_bom.csv        bill of materials (Link column = Datasheet field, e.g. reichelt)
#   1w-If_schematic.pdf  schematic
#   1w-If_layers.png     top copper | bottom copper | top silkscreen, side by side
#   1w-If_rendering.png  3D render (KiCad raytracer, high quality)
#   *_lowres.png             half-size previews of the two images for the README
#
# Usage: hardware/export-doc.sh [bom|schematic|layers|rendering ...]   (default: all)
# Requires: kicad-cli (KiCad 10), rsvg-convert, ImageMagick 7 (magick)
set -euo pipefail

HW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOC_DIR="$(cd "$HW_DIR/doc" && pwd)"
SCH="$HW_DIR/1w-If.kicad_sch"
PCB="$HW_DIR/1w-If.kicad_pcb"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

export_bom() {
    echo "BOM -> 1w-If_bom.csv"
    kicad-cli sch export bom "$SCH" -o "$DOC_DIR/1w-If_bom.csv" \
        --fields 'Reference,Value,LCSC,Footprint,${QUANTITY},${DNP},Datasheet' \
        --labels 'Reference,Value,LCSC,Footprint,Qty,DNP,Link' \
        --group-by 'Value,Footprint,LCSC,${DNP}' \
        --sort-field Reference --ref-range-delimiter '-' >/dev/null
}

export_schematic() {
    echo "Schematic -> 1w-If_schematic.pdf"
    kicad-cli sch export pdf "$SCH" -o "$DOC_DIR/1w-If_schematic.pdf" >/dev/null
}

export_layers() {
    echo "Layers -> 1w-If_layers.png"
    local bg="#ffffff" dpi=600 panels=()
    local font; font="$(fc-match -f "%{file}" "Montserrat:semibold")"
    # layer list | caption | extra kicad-cli options
    # (silkscreen in black: its theme colour is light yellow, unreadable on white)
    local -a views=(
        "F.Cu,Edge.Cuts|Top copper (F.Cu)|"
        "B.Cu,Edge.Cuts|Bottom copper (B.Cu), seen from top|"
        "F.SilkS,Edge.Cuts|Top silkscreen (F.SilkS)|--black-and-white"
    )
    local i=0
    for view in "${views[@]}"; do
        local layers caption opts
        IFS='|' read -r layers caption opts <<< "$view"
        kicad-cli pcb export svg "$PCB" -o "$TMP/$i.svg" --layers "$layers" \
            --mode-single --fit-page-to-board --exclude-drawing-sheet \
            --drill-shape-opt 2 $opts >/dev/null
        rsvg-convert --dpi-x $dpi --dpi-y $dpi --background-color "$bg" "$TMP/$i.svg" -o "$TMP/$i.png"
        # margin around the board, caption on top
        magick "$TMP/$i.png" -bordercolor "$bg" -border 80 \
            -background "$bg" -fill "#222222" -font "$font" -pointsize 64 \
            -gravity center label:"$caption" +swap -append "$TMP/p$i.png"
        panels+=("$TMP/p$i.png")
        i=$((i + 1))
    done
    magick "${panels[@]}" -background "$bg" -gravity center +append \
        -bordercolor "$bg" -border 40 "$DOC_DIR/1w-If_layers.png"
    lowres 1w-If_layers
}

# half-size preview for the README
lowres() {
    magick "$DOC_DIR/$1.png" -resize 50% "$DOC_DIR/${1}_lowres.png"
}

export_rendering() {
    echo "3D render -> 1w-If_rendering.png (takes a few seconds)"
    # KiCad rounds the image size (3032x1382 yields 3000x1376); trim to 3000x1350,
    # the size of the original render.
    kicad-cli pcb render "$PCB" -o "$DOC_DIR/1w-If_rendering.png" \
        --rotate '-55,0,35' --perspective --zoom 0.95 --pan '0,1.2,0' \
        --quality high --background opaque -w 3032 -h 1382 >/dev/null
    magick "$DOC_DIR/1w-If_rendering.png" -gravity center -crop 3000x1350+0+0 +repage \
        "$DOC_DIR/1w-If_rendering.png"
    lowres 1w-If_rendering
}

targets=("$@")
[ ${#targets[@]} -eq 0 ] && targets=(bom schematic layers rendering)
for t in "${targets[@]}"; do
    case "$t" in
        bom) export_bom ;;
        schematic) export_schematic ;;
        layers) export_layers ;;
        rendering) export_rendering ;;
        *) echo "unknown target: $t (bom|schematic|layers|rendering)" >&2; exit 1 ;;
    esac
done
