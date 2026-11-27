MILL ?= mill

compile:
	$(MILL) -i CoupledL2Verification.compile

verify:
	python3 ../runner.py

auto:
	python3 ../runner.py --search

clean:
	rm -rf ./build

bsp:
	$(MILL) -i mill.bsp.BSP/install

idea:
	$(MILL) -i mill.idea.GenIdea/idea

reformat:
	$(MILL) -i __.reformat

checkformat:
	$(MILL) -i __.checkFormat
