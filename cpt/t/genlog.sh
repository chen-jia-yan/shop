printf '\033[31mstart\033[0m\n'
i=0; while [ $i -lt 200 ]; do echo "downloading..."; i=$((i+1)); done
i=0; while [ $i -lt 150 ]; do echo "step $i ok"; i=$((i+1)); done
echo "Error: module not found"
i=0; while [ $i -lt 100 ]; do echo "tail $i"; i=$((i+1)); done
