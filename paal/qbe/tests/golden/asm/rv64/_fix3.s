.text
.balign 16
test:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t0, 100
	li a0, 0
.L1:
	li t1, 10
	slt t1, t1, t0
	xor t1, t1, 1
	bnez t1, .L3
	subw a0, a0, t0
	j .L4
.L3:
	addw a0, a0, t0
	li t1, 1
	subw t0, t0, t1
.L4:
	li t1, 1
	subw t0, t0, t1
	bnez t0, .L1
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
