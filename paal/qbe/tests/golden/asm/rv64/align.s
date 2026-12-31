.text
.balign 16
.globl test
test:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -32
	add t0, fp, -16
	add t1, t0, 8
	sraw t0, t1, 3
	srlw t0, t0, 28
	addw t0, t1, t0
	li t2, -16
	and t0, t0, t2
	subw t0, t1, t0
	sw t0, 0(t1)
	sw t0, a, t6
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
